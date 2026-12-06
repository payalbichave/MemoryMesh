"""Memory chat: answer from verified memory, learn from statements, and ask when facts disagree."""
import json
import logging
import re
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..config import settings
from ..models import Memory
from ..schemas import MemoryCreate
from .baselines import Note, latest_matching_note
from .processor import process_memory
from .retrieval import answer_question

logger = logging.getLogger("memorymesh.chat")

QUESTION_START = re.compile(
    r"^(?:what|which|who|whom|whose|when|where|why|how|does|do|did|is|are|was|were|can|could|should|has|have|tell me|show me|list|give me)\b",
    re.I,
)
MAX_STATEMENTS_PER_MESSAGE = 5


def is_question(message: str) -> bool:
    text = message.strip()
    return text.endswith("?") or bool(QUESTION_START.match(text))


LEAD_IN = re.compile(r"^(?:please\s+)?(?:remember|note|fyi|just so you know|for the record)(?:\s+that)?[:,]?\s+", re.I)


def split_statements(message: str) -> list[str]:
    parts = [LEAD_IN.sub("", p.strip()) for p in re.split(r"(?<=[.!;])\s+|\n+", message) if p.strip()]
    parts = [p[:1].upper() + p[1:] for p in parts if p]
    return [p for p in parts if len(p) >= 4][:MAX_STATEMENTS_PER_MESSAGE]


def _cite(m: Memory) -> dict:
    return {
        "id": m.id,
        "entity": m.entity,
        "attribute": m.attribute,
        "value": m.value,
        "context": m.context,
        "status": m.status,
        "confidence": m.confidence,
        "source": m.source.name if m.source else None,
        "valid_from": m.valid_from,
        "valid_to": m.valid_to,
    }


def learn(db: Session, user_id: int, message: str) -> dict:
    outcomes = []
    for statement in split_statements(message):
        payload = MemoryCreate(
            statement=statement,
            source_type="chat",
            source_name="Memory chat",
            source_reliability=0.7,
        )
        result = process_memory(db, user_id, payload)
        memory, conflict = result["memory"], result["conflict"]
        existing = db.get(Memory, conflict.existing_memory_id) if conflict and conflict.existing_memory_id else None
        replaced = None
        if result["decision"] == "REPLACE":
            replaced = db.scalar(select(Memory).where(Memory.user_id == user_id, Memory.superseded_by_id == memory.id))
        outcomes.append({
            "statement": statement,
            "decision": result["decision"],
            "conflict_type": result["conflict_type"],
            "reason": result["reason"],
            "memory": _cite(memory),
            "conflict_id": conflict.id if conflict and conflict.status == "pending" else None,
            "existing": _cite(existing) if existing else None,
            "replaced": _cite(replaced) if replaced else None,
        })
    return {"mode": "learned", "reply": _learned_reply(outcomes), "outcomes": outcomes}


def _fact(c: dict) -> str:
    if c["attribute"] == "statement":
        return f"“{c['value']}”"
    scope = f" in {c['context']}" if c.get("context") and c["context"] != "general" else ""
    return f"{c['entity']}'s {c['attribute']}{scope} is {c['value']}"


def _learned_reply(outcomes: list[dict]) -> str:
    if not outcomes:
        return "I didn't find a statement to remember. Try a full sentence, like “The billing API uses PostgreSQL.”"
    lines = []
    for o in outcomes:
        m = o["memory"]
        if o["decision"] == "PENDING" and o["existing"]:
            lines.append(
                f"This contradicts what I already know: {_fact(o['existing'])} (from {o['existing']['source'] or 'an earlier source'}). "
                "I haven't changed anything. Which one is correct?"
            )
        elif o["decision"] == "REPLACE" and o["replaced"]:
            lines.append(f"Updated: {_fact(m)}. I kept {o['replaced']['value']} as history.")
        elif o["decision"] == "REJECT":
            lines.append(f"I already have that fact ({_fact(m)}), so I didn't store it twice.")
        elif o["decision"] == "MODIFY":
            lines.append(f"Merged into the existing fact: {_fact(m)}.")
        elif m["attribute"] == "statement":
            lines.append(f"Saved as a note: {_fact(m)}. I couldn't find a single clear fact in it, so it won't be checked for conflicts.")
        else:
            lines.append(f"Remembered: {_fact(m)}.")
    return " ".join(lines)


def _naive_answer(db: Session, user_id: int, question: str) -> dict | None:
    rows = db.scalars(select(Memory).where(Memory.user_id == user_id).order_by(Memory.id)).all()
    notes = [Note(id=m.id, statement=m.statement, order=i) for i, m in enumerate(rows)]
    note = latest_matching_note(question, notes)
    if not note:
        return None
    return {"reply": note.statement, "memory_id": note.id}


def _compose_with_llm(question: str, deterministic: str, citations: list[dict], history: list[dict]) -> str | None:
    """Optional: let the model phrase the answer, using only the verified records it is given."""
    if not settings.openai_api_key or not citations:
        return None
    try:
        records = json.dumps([{k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in c.items()} for c in citations[:8]])
        convo = "\n".join(f"{h['role']}: {h['content']}" for h in history[-6:])
        response = httpx.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
            json={
                "model": settings.openai_model,
                "instructions": (
                    "You answer questions using ONLY the memory records provided. Cite records as [#id]. "
                    "If records with status 'disputed' are involved, say the information is disputed and name both values. "
                    "Never invent facts, dates or sources. Keep the answer under 80 words. "
                    "The verified rule-based answer is authoritative; do not contradict it."
                ),
                "input": f"Conversation so far:\n{convo}\n\nQuestion: {question}\n\nVerified answer: {deterministic}\n\nRecords: {records}",
                "max_output_tokens": 220,
                "store": False,
            },
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        text = next(c["text"] for item in payload.get("output", []) for c in item.get("content", []) if c.get("type") == "output_text")
        text = text.strip()
        return text if 0 < len(text) <= 1200 else None
    except Exception as exc:
        logger.info("Optional chat composition unavailable (%s)", type(exc).__name__)
        return None


def answer(db: Session, user_id: int, question: str, history: list[dict], as_of: datetime | None = None) -> dict:
    result = answer_question(db, user_id, question, as_of)
    ids = [m["id"] for m in result["memories"]]
    rows = db.scalars(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user_id, Memory.id.in_(ids))).unique().all() if ids else []
    by_id = {m.id: m for m in rows}
    citations = [_cite(by_id[i]) for i in ids if i in by_id]
    composed = _compose_with_llm(question, result["answer"], citations, history)
    naive = _naive_answer(db, user_id, question)
    differs = bool(naive) and (naive["memory_id"] not in ids[:1] or any(c["status"] == "disputed" for c in citations))
    return {
        "mode": "answer",
        "reply": composed or result["answer"],
        "verified_answer": result["answer"],
        "llm_used": composed is not None,
        "uncertainty": result.get("uncertainty"),
        "citations": citations,
        "baseline": {**naive, "differs": differs} if naive else None,
    }
