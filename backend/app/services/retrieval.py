import math
import re
from datetime import datetime, timezone, timedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload
from ..models import Activity, Conflict, EntityAlias, Memory
from .llm import embed_text
from .memory_engine import as_utc, key, parse_date, same_entity



def describe_fact(entity: str, memory, past: bool = False) -> str:
    """Phrase a stored fact as a readable sentence, e.g. "The staging server's database engine is PostgreSQL."."""
    if memory.attribute == "statement":
        text = memory.value.rstrip(".")
        return f"Previously: {text}." if past else f"{text}."
    owner = f"{entity}'" if entity.endswith("s") else f"{entity}'s"
    verb = "was" if past else "is"
    sentence = f"{owner} {memory.attribute} {verb} {memory.value}."
    return f"Previously, {sentence[0].lower() + sentence[1:] if sentence.startswith('The ') else sentence}" if past else sentence

def cosine(left: list[float] | None, right: list[float] | None) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    denom = math.sqrt(sum(a * a for a in left) * sum(b * b for b in right))
    return dot / denom if denom else 0.0


def answer_question(db: Session, user_id: int, question: str, as_of: datetime | None = None, use_llm: bool = True) -> dict:
    now = as_of or datetime.now(timezone.utc)
    now = now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    source_question = bool(re.search(r"\bsource|provenance|who confirmed\b", question, re.I))
    prior_question = None
    if source_question and re.search(r"this information|that information|it\b", question, re.I):
        prior_question = db.scalar(select(Activity.message).where(Activity.user_id == user_id, Activity.event_type == "memory_search").order_by(Activity.created_at.desc()).limit(1))
    effective_question = f"{prior_question or ''} {question}".strip()
    records = db.scalars(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user_id).order_by(Memory.recorded_at.desc())).unique().all()
    entities = sorted({m.entity for m in records}, key=len, reverse=True)
    aliases = db.scalars(select(EntityAlias).where(EntityAlias.user_id == user_id).order_by(func.length(EntityAlias.alias).desc())).all()
    entity = next((a.canonical_entity for a in aliases if re.search(r"\b" + re.escape(a.alias) + r"\b", effective_question, re.I)), None)
    if not entity:
        entity = next((e for e in entities if re.search(r"\b" + re.escape(e) + r"\b", effective_question, re.I)), None)
    if not entity:
        # "Billing Gateway" in a question should find an entity stored as "The Billing Gateway".
        bare = {re.sub(r"^(?:the|a|an)\s+", "", e, flags=re.I): e for e in entities}
        entity = next((full for short, full in sorted(bare.items(), key=lambda kv: len(kv[0]), reverse=True) if short and re.search(r"\b" + re.escape(short) + r"\b", effective_question, re.I)), None)
    if not entity and "User" in entities and re.search(r"\b(?:i|i'm|im|my|me|am i)\b", effective_question, re.I):
        entity = "User"
    asked_previous = bool(re.search(r"previous|previously|before|used to", effective_question, re.I))
    date_match = re.search(r"\b(?:on|as of)\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})", effective_question, re.I)
    if date_match:
        parsed = parse_date(date_match.group(0))
        if parsed:
            now = parsed + timedelta(days=1) - timedelta(microseconds=1)

    # List questions such as “Which servers use Python 3.12?” do not name one entity.
    if not entity and re.search(r"\bwhich (?:servers|entities|services|applications)\b", effective_question, re.I):
        version = re.search(r"\b(?:Python|Node(?:\.js)?|PostgreSQL|Java|Ruby)\s*[0-9]+(?:\.[0-9]+){0,2}\b", effective_question, re.I)
        if version:
            requested = key(version.group(0))
            matches = [m for m in records if m.status not in {"rejected", "archived", "corrected", "disputed"} and key(m.value) == requested and (m.valid_from is None or as_utc(m.valid_from) <= now) and (m.valid_to is None or now < as_utc(m.valid_to))]
            if matches:
                claims = ", ".join(sorted({m.entity for m in matches}))
                return {"answer": f"{claims} currently match {version.group(0)} in the stored records.", "memories": [_memory_result(m) for m in matches], "sources": [_source_result(m) for m in matches], "uncertainty": None, "query_time": now, "entity": None}

    def _stem(word: str) -> str:
        w = word.lower()
        if w.endswith("ies") and len(w) > 4:
            return w[:-3] + "y"
        if w.endswith("s") and not w.endswith("ss") and len(w) > 4:
            return w[:-1]
        return w

    if not entity:
        _generic = {
            "the", "and", "for", "with", "from", "that", "this", "what", "which", "where",
            "when", "who", "whom", "whose", "why", "how", "does", "did", "are", "was",
            "were", "has", "have", "had", "can", "could", "will", "would", "should",
            "tell", "show", "find", "search", "about", "into", "current", "currently",
            "use", "uses", "using", "used", "memory", "memories", "fact", "facts",
            "server", "employee", "project", "system", "service", "node", "api", "user",
            "many", "days", "day",
        }
        q_tokens = {_stem(t) for t in re.findall(r"[a-zA-Z0-9]+", effective_question) if len(t) >= 3 and t.lower() not in _generic}
        if q_tokens:
            scored_entities = []
            for e in entities:
                e_tokens = {_stem(t) for t in re.findall(r"[a-zA-Z0-9]+", e) if len(t) >= 3 and t.lower() not in _generic}
                overlap = len(q_tokens & e_tokens)
                if overlap > 0:
                    scored_entities.append((overlap, len(e), e))
            if scored_entities:
                scored_entities.sort(reverse=True)
                entity = scored_entities[0][2]

    if not entity:
        query_embedding = embed_text(effective_question) if use_llm else None
        ranked = sorted(((cosine(query_embedding, m.embedding), m) for m in records if m.embedding), key=lambda pair: pair[0], reverse=True)
        if ranked and ranked[0][0] >= 0.35:
            entity = ranked[0][1].entity

    if not entity:
        _stop = {
            "the", "and", "for", "with", "from", "that", "this", "what", "which", "where",
            "when", "who", "whom", "whose", "why", "how", "does", "did", "are", "was",
            "were", "has", "have", "had", "can", "could", "will", "would", "should",
            "tell", "show", "find", "search", "about", "into", "current", "currently",
            "use", "uses", "using", "used", "memory", "memories", "fact", "facts", "know",
            "stored", "all", "list", "give", "everything", "records", "many",
        }
        keywords = [_stem(t) for t in re.findall(r"[a-zA-Z0-9]+", effective_question) if len(t) >= 3 and t.lower() not in _stop]
        live_records = [m for m in records if m.status not in {"rejected", "archived", "corrected"}]
        if not asked_previous and not date_match and as_of is None:
            current_pool = [m for m in live_records if m.status in {"active", "future", "disputed"}]
            search_pool = current_pool or live_records
        else:
            search_pool = live_records
        if keywords and search_pool:
            scored = []
            for m in search_pool:
                haystack = f"{m.entity} {m.attribute} {m.value} {m.statement} {m.context}".lower()
                hay_stems = {_stem(t) for t in re.findall(r"[a-zA-Z0-9]+", haystack)}
                hits = sum(1 for kw in keywords if kw in hay_stems or kw in haystack)
                if hits > 0:
                    active_bonus = 1 if m.status == "active" else 0
                    scored.append((hits, active_bonus, m.confidence, m.recorded_at, m))
            if scored:
                scored.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
                top_matches = [item[4] for item in scored[:6]]
                summary = "; ".join(f"{m.entity}: {m.statement}" for m in top_matches[:3])
                return {
                    "answer": f"Found {len(scored)} matching record(s): {summary}.",
                    "memories": [_memory_result(m) for m in top_matches],
                    "sources": [_source_result(m) for m in top_matches],
                    "uncertainty": None,
                    "query_time": now,
                    "entity": top_matches[0].entity if len({m.entity for m in top_matches}) == 1 else None,
                }
        if not keywords and live_records and re.search(r"\b(?:all|list|show|summary|memories|records|everything|stored)\b", effective_question, re.I):
            top_active = [m for m in live_records if m.status == "active"][:6] or live_records[:6]
            summary = "; ".join(f"{m.entity}: {m.statement}" for m in top_active[:3])
            return {
                "answer": f"Showing {len(top_active)} stored record(s): {summary}.",
                "memories": [_memory_result(m) for m in top_active],
                "sources": [_source_result(m) for m in top_active],
                "uncertainty": None,
                "query_time": now,
                "entity": None,
            }
        sample_entities = ", ".join(entities[:4])
        hint = f" Known entities in this workspace: {sample_entities}." if sample_entities else " Add a memory first to search your workspace."
        return {
            "answer": "I could not identify a matching entity or keyword in this question from the stored memories.",
            "memories": [],
            "sources": [],
            "uncertainty": f"No matching entity or keyword was found.{hint}",
        }

    entity_records = [m for m in records if same_entity(m.entity, entity)]
    attr_filters = [
        (r"\b(?:python|programming language|language version)\b", ("programming language version",)),
        (r"\b(?:department|dept|team|division)\b", ("department", "workplace")),
        (r"\b(?:work|workplace|company|office)\b", ("department", "workplace")),
        (r"\b(?:owner|owns|own|maintainer|maintains|responsible)\b", ("owner", "maintainer")),
        (r"\b(?:manager|lead|manages|leads)\b", ("manager", "lead", "team lead")),
        (r"\b(?:role|title|job|position)\b", ("role",)),
        (r"\b(?:live|lives|location|city|based|located)\b", ("location",)),
        (r"\b(?:focus|focusing|learning|studying|working on)\b", ("current focus",)),
        (r"\b(?:database|postgres|postgresql|mysql|mongodb|redis)\b", ("database engine",)),
        (r"\b(?:os|operating system|ubuntu|linux|windows)\b", ("operating system",)),
        (r"\b(?:compatible|compatibility|supports?)\b", ("runtime compatibility",)),
        (r"\b(?:region|regions)\b", ("region", "regions", "supported regions")),
        (r"\b(?:version)\b", ("programming language version", "runtime version", "database engine", "version")),
    ]
    matched_attrs = next((attrs for pat, attrs in attr_filters if re.search(pat, effective_question, re.I)), None)
    candidates = [m for m in entity_records if not matched_attrs or m.attribute.lower() in matched_attrs]
    if not candidates:
        candidates = entity_records
    requested_context = next((c for c in ("production", "staging", "development", "testing", "test", "qa", "personal", "work") if re.search(r"\b" + c + r"\b", effective_question, re.I)), None)
    if requested_context:
        candidates = [m for m in candidates if key(m.context) in {key(requested_context), "general"}]

    # No environment named: answer for the general (or production) fact and mention the others,
    # instead of letting an environment-specific record win on confidence alone.
    other_contexts: list[Memory] = []
    if not requested_context:
        contexts = {key(m.context) for m in candidates}
        primary = "general" if "general" in contexts else ("production" if "production" in contexts else None)
        if primary and len(contexts) > 1:
            other_contexts = [m for m in candidates if key(m.context) != primary]
            candidates = [m for m in candidates if key(m.context) == primary]

    if asked_previous and not date_match and as_of is None:
        candidates = [m for m in candidates if m.status not in {"rejected", "archived", "corrected", "disputed"}]
        candidates.sort(key=lambda m: (as_utc(m.valid_from) or as_utc(m.recorded_at), as_utc(m.recorded_at)), reverse=True)
        current = [m for m in candidates if m.status in {"active", "future"} and (m.valid_to is None or as_utc(m.valid_to) > datetime.now(timezone.utc)) and (m.valid_from is None or as_utc(m.valid_from) <= datetime.now(timezone.utc))]
        if current:
            candidates = [m for m in candidates if m.id != current[0].id and m.status == "historical"]
        if candidates:
            latest = max(as_utc(m.valid_from) or as_utc(m.recorded_at) for m in candidates)
            candidates = [m for m in candidates if (as_utc(m.valid_from) or as_utc(m.recorded_at)) == latest]
    else:
        candidates = [m for m in candidates if m.status not in {"rejected", "archived", "corrected"} and (m.valid_from is None or as_utc(m.valid_from) <= now) and (m.valid_to is None or now < as_utc(m.valid_to))]

    scoped_candidates = []
    if requested_context:
        scoped_candidates = [m for m in candidates if key(m.context) == key(requested_context)]
        if scoped_candidates:
            candidates = scoped_candidates

    pending = db.scalars(select(Conflict).where(Conflict.user_id == user_id, Conflict.status == "pending")).all()
    disputed_ids = {c.existing_memory_id for c in pending} | {c.incoming_memory_id for c in pending}
    # An undated “currently” claim cannot rewrite a specific historical date.
    competing = [] if date_match or as_of is not None or asked_previous else [m for m in entity_records if m.id in disputed_ids and (not matched_attrs or m.attribute.lower() in matched_attrs)]
    if requested_context:
        competing = [m for m in competing if key(m.context) in {key(requested_context), "general"}]
    if competing:
        context_competing = [m for m in competing if requested_context and key(m.context) == key(requested_context)]
        general_competing = [m for m in competing if key(m.context) == "general"]
        if requested_context and context_competing:
            candidates = context_competing + [m for m in general_competing if m not in context_competing]
            claims = " and ".join(f"{m.value} (memory {m.id}, confidence {m.confidence:.2f})" for m in context_competing)
            answer = f"In {requested_context}, this information is disputed: {claims}. A conflict is awaiting resolution."
            if general_competing:
                general_claims = " and ".join(f"{m.value} (memory {m.id}, confidence {m.confidence:.2f})" for m in general_competing)
                answer += f" A separate general-context claim is also disputed: {general_claims}."
            uncertainty = "Pending conflict requires human review."
        elif requested_context and scoped_candidates and general_competing:
            scoped = max(scoped_candidates, key=lambda m: (m.confidence, as_utc(m.recorded_at) or datetime.min.replace(tzinfo=timezone.utc)))
            candidates = scoped_candidates + [m for m in general_competing if m not in scoped_candidates]
            general_claims = " and ".join(f"{m.value} (memory {m.id}, confidence {m.confidence:.2f})" for m in general_competing)
            answer = f"In {requested_context}, {describe_fact(entity, scoped).rstrip('.')} (memory {scoped.id}). A separate general-context claim is disputed: {general_claims}. A conflict is awaiting resolution."
            uncertainty = "The context-specific record is available, but a general-context contradiction still requires human review."
        else:
            candidates = competing
            claims = " and ".join(f"{m.value} (memory {m.id}, confidence {m.confidence:.2f})" for m in candidates)
            answer = f"This information is disputed: {claims}. A conflict is awaiting resolution."
            uncertainty = "Pending conflict requires human review."
    elif not candidates:
        answer, uncertainty = f"No stored memory for {entity} is valid at {now.date().isoformat()}.", "The available records do not establish a value for the requested time."
    elif source_question:
        unique_sources = list(dict.fromkeys(m.source.name if m.source else "Unknown source" for m in candidates))
        answer = f"Source provenance for {entity}: " + "; ".join(unique_sources) + "."
        uncertainty = None
    else:
        candidates.sort(key=lambda m: (m.confidence, as_utc(m.recorded_at) or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
        chosen = candidates[0]
        answer = describe_fact(entity, chosen, past=asked_previous)
        if not asked_previous:
            elsewhere = {}
            for m in other_contexts:
                live = m.status in {"active", "future"} and (m.valid_from is None or as_utc(m.valid_from) <= now) and (m.valid_to is None or now < as_utc(m.valid_to))
                if live and m.attribute == chosen.attribute and key(m.value) != key(chosen.value):
                    elsewhere.setdefault(m.context, m)
            if elsewhere:
                answer += " " + " ".join(f"In {ctx}, it is {m.value}." for ctx, m in sorted(elsewhere.items()))
                candidates = candidates + list(elsewhere.values())
        uncertainty = None
    return {"answer": answer, "memories": [_memory_result(m) for m in candidates], "sources": [_source_result(m) for m in candidates], "uncertainty": uncertainty, "query_time": now, "entity": entity}


def _memory_result(m: Memory) -> dict:
    return {"id": m.id, "entity": m.entity, "attribute": m.attribute, "value": m.value, "context": m.context, "status": m.status, "valid_from": m.valid_from, "valid_to": m.valid_to, "confidence": m.confidence, "source_id": m.source_id, "statement": m.statement}


def _source_result(m: Memory) -> dict:
    return {"source_id": m.source_id, "name": m.source.name if m.source else "Unknown source", "reference": m.source.reference if m.source else None, "reliability": m.source.reliability if m.source else None}

