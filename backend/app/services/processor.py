import re
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from ..models import Activity, Conflict, Dependency, EntityAlias, Memory, Relation, Source, User
from .memory_engine import as_utc, classify, extract, key, score_confidence, same_entity
from .llm import embed_text, refine_extraction



# Plain-language names for decisions, used in the activity log.
DECISION_LABELS = {
    "COEXIST": "Saved",
    "REJECT": "Duplicate not stored",
    "MODIFY": "Merged into existing fact",
    "REPLACE": "Replaced previous version",
    "PENDING": "Held for review",
    "HISTORY": "Added as earlier history",
}

def utcnow():
    return datetime.now(timezone.utc)


def process_memory(db: Session, user_id: int, payload, *, source_override: dict | None = None, doc_location: str | None = None, use_llm: bool = True) -> dict:
    # Serialize decisions for a user so simultaneous writes compare against committed state.
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    fact = extract(payload.statement, payload.context)
    alias = db.scalar(select(EntityAlias).where(EntityAlias.user_id == user_id, EntityAlias.normalized_alias == key(fact["entity"])))
    if alias:
        fact["entity"] = alias.canonical_entity
        canonical_memory = db.scalar(select(Memory).where(Memory.user_id == user_id, Memory.entity_key == alias.canonical_key).order_by(Memory.id).limit(1))
        if canonical_memory:
            fact["entity_type"] = canonical_memory.entity_type
    extraction_method = "deterministic_rules"
    if fact["attribute"] == "statement" and use_llm:
        refined = refine_extraction(payload.statement, fact)
        if refined:
            fact = refined
            extraction_method = "rules_plus_openai"
    if payload.effective_date:
        fact["effective_date"] = payload.effective_date
    reliability = source_override.get("reliability", payload.source_reliability) if source_override else payload.source_reliability
    certainty = 0.87 if extraction_method == "rules_plus_openai" else (0.91 if fact["attribute"] != "statement" else 0.62)
    confidence, factors = score_confidence(reliability, certainty)
    if payload.confidence is not None:
        confidence = payload.confidence
        factors["user_supplied_confidence"] = payload.confidence
    now = utcnow()
    embedding = embed_text(payload.statement) if use_llm else None
    source_data = source_override or {"source_type": payload.source_type, "name": payload.source_name or "Direct user input", "reference": payload.source_reference, "author": payload.source_author, "reliability": reliability, "metadata": {}}
    source = Source(user_id=user_id, source_type=source_data["source_type"], name=source_data["name"], reference=source_data.get("reference"), author=source_data.get("author"), reliability=reliability, metadata_json=source_data.get("metadata", {}))
    db.add(source)
    db.flush()
    incoming = Memory(user_id=user_id, source_id=source.id, entity=fact["entity"], entity_key=key(fact["entity"]), entity_type=fact["entity_type"], attribute=fact["attribute"], attribute_key=key(fact["attribute"]), value=fact["value"], normalized_value=fact["normalized_value"], statement=payload.statement.strip(), embedding=embedding, context=fact["context"], status="active", confidence=confidence, confidence_factors=factors, extraction_method=extraction_method, verification_status="unverified", supporting_text=payload.statement.strip(), document_location=doc_location, valid_from=fact["effective_date"] or now, valid_from_inferred=fact["effective_date"] is None, valid_to=payload.effective_end, recorded_at=now, metadata_json=payload.metadata)
    db.add(incoming)
    db.flush()
    db.add(Relation(user_id=user_id, from_memory_id=incoming.id, to_memory_id=None, relation_type="MEMORY_SUPPORTED_BY_SOURCE", label=source.name, metadata_json={"source_id": source.id}))

    candidates = db.scalars(
        select(Memory)
        .options(joinedload(Memory.source))
        .where(
            Memory.user_id == user_id,
            Memory.id != incoming.id,
            Memory.entity_key == incoming.entity_key,
            Memory.attribute_key == incoming.attribute_key,
        )
        .order_by(Memory.recorded_at.desc())
    ).unique().all()
    live_candidates = [
        m for m in candidates
        if m.status in {"active", "future", "disputed"} or (m.valid_to and as_utc(m.valid_to) > now)
    ]
    same_ctx_active = [m for m in live_candidates if m.context == incoming.context and m.status in {"active", "future"}]
    same_ctx_all = [m for m in live_candidates if m.context == incoming.context]
    incoming_fact_probe = {**fact, "source_type": source.source_type}
    exact_dup = next(
        (
            m for m in same_ctx_active + [d for d in same_ctx_all if d.status == "disputed"]
            if classify(
                incoming_fact_probe,
                {"entity": m.entity, "attribute": m.attribute, "value": m.value, "normalized_value": m.normalized_value, "context": m.context, "source_type": m.source.source_type if m.source else "unknown"},
            ) == "EXACT_DUPLICATE"
        ),
        None,
    )
    relevant = exact_dup or (same_ctx_active[0] if same_ctx_active else (same_ctx_all[0] if same_ctx_all else (live_candidates[0] if live_candidates else None)))
    decision = "COEXIST"
    conflict_type = "UNRELATED"
    reason = "No conflicting fact with the same entity, attribute, and context was found; both records are preserved."
    conflict = None
    if relevant:
        existing_fact = {"entity": relevant.entity, "attribute": relevant.attribute, "value": relevant.value, "normalized_value": relevant.normalized_value, "context": relevant.context, "source_type": relevant.source.source_type if relevant.source else "unknown"}
        incoming_fact = {**fact, "source_type": source.source_type}
        conflict_type = classify(incoming_fact, existing_fact)
        if conflict_type == "EXACT_DUPLICATE":
            decision, incoming.status = "REJECT", "rejected"
            reason = "The same normalized value already exists for this entity, attribute, and context. The incoming record is retained in the audit history."
            if relevant.source and relevant.source.name != source.name:
                existing_factors = dict(relevant.confidence_factors or {})
                existing_factors["corroborating_evidence"] = min(1.0, float(existing_factors.get("corroborating_evidence", 0.0)) + 0.1)
                relevant.confidence = round(min(0.99, relevant.confidence + 0.04), 3)
                relevant.confidence_factors = existing_factors
                db.add(Relation(user_id=user_id, from_memory_id=incoming.id, to_memory_id=relevant.id, relation_type="MEMORY_CORROBORATES_MEMORY", label="independent source"))
        elif conflict_type == "PARTIAL_UPDATE":
            decision = "MODIFY"
            old_tokens = [x.strip() for x in re.split(r"[,;|]", relevant.value) if x.strip()]
            new_tokens = [x.strip() for x in re.split(r"[,;|]", incoming.value) if x.strip()]
            combined = list(old_tokens)
            for item in new_tokens:
                if item.casefold() not in {x.casefold() for x in combined}:
                    combined.append(item)
            incoming.value = ", ".join(combined)
            incoming.normalized_value = key(incoming.value)
            relevant.valid_to = now
            relevant.superseded_at = now
            relevant.superseded_by_id = incoming.id
            relevant.status = "historical"
            incoming.status = "active"
            reason = "The new value overlaps a compatible multi-part fact. MemoryMesh preserved the existing items, added the new information, and retained the prior version."
            db.add(Relation(user_id=user_id, from_memory_id=incoming.id, to_memory_id=relevant.id, relation_type="MEMORY_SUPERSEDES_MEMORY", label="partial modification"))
            for dep in db.scalars(select(Dependency).where(Dependency.user_id == user_id, Dependency.parent_memory_id == relevant.id)).all():
                dep.status = "revalidate"
                dep.reviewed_at = None
                dep.review_note = None
        elif conflict_type == "TEMPORAL_UPDATE" and not relevant.valid_from_inferred and relevant.valid_from and as_utc(fact["effective_date"]) < as_utc(relevant.valid_from):
            # Late-arriving history: the incoming fact took effect before the current one, so it is
            # stored as a past version instead of replacing what is true now.
            decision = "HISTORY"
            incoming.valid_to = relevant.valid_from
            incoming.status = "historical"
            incoming.superseded_at = now
            incoming.superseded_by_id = relevant.id
            reason = (
                f"The new value took effect on {as_utc(fact['effective_date']).date().isoformat()}, before the current value "
                f"({as_utc(relevant.valid_from).date().isoformat()}). It was added to the history; the current value is unchanged."
            )
            db.add(Relation(user_id=user_id, from_memory_id=relevant.id, to_memory_id=incoming.id, relation_type="MEMORY_SUPERSEDES_MEMORY", label="later version"))
        elif conflict_type == "TEMPORAL_UPDATE":
            decision = "REPLACE"
            effective = fact["effective_date"]
            if relevant.valid_from_inferred and relevant.valid_from and as_utc(effective) < as_utc(relevant.valid_from):
                relevant.valid_from = None
                relevant.valid_from_inferred = False
            relevant.valid_to = effective
            relevant.superseded_at = now
            relevant.superseded_by_id = incoming.id
            relevant.status = "historical" if as_utc(effective) <= now else "active"
            incoming.status = "active" if as_utc(effective) <= now else "future"
            reason = f"An explicit effective date ({effective.date().isoformat()}) supports a temporal change. The previous value is preserved with its validity closed at that date."
            db.add(Relation(user_id=user_id, from_memory_id=incoming.id, to_memory_id=relevant.id, relation_type="MEMORY_SUPERSEDES_MEMORY", label="supersedes"))
            for dep in db.scalars(select(Dependency).where(Dependency.user_id == user_id, Dependency.parent_memory_id == relevant.id)).all():
                dep.status = "revalidate"
                dep.reviewed_at = None
                dep.review_note = None
        else:
            if incoming.attribute == "statement" or relevant.attribute == "statement":
                conflict_type = "UNCERTAIN"
            decision = "COEXIST" if conflict_type == "CONTEXT_DIFFERENCE" else "REJECT"
            if conflict_type == "CONTEXT_DIFFERENCE":
                reason = "The statements apply to different contexts, so both can be valid at the same time."
            else:
                incoming.status = "disputed"
                decision = "PENDING"
                if relevant.source_id and relevant.source and (relevant.source.name != source.name or relevant.source.source_type != source.source_type):
                    conflict_type = "SOURCE_CONFLICT"
                reason = "The claims disagree and no reliable effective date establishes which should be current. Recency alone is not used to choose a winner; human review is required."
                if relevant.confidence > confidence + 0.12:
                    recommendation = "keep_existing"
                elif confidence > relevant.confidence + 0.12:
                    recommendation = "accept_new"
                else:
                    recommendation = "keep_both"
                conflict = Conflict(user_id=user_id, existing_memory_id=relevant.id, incoming_memory_id=incoming.id, conflict_type=conflict_type, status="pending", recommended_decision=recommendation, reason=reason, confidence=round(abs(relevant.confidence - confidence), 3), evidence={"existing": {"memory_id": relevant.id, "statement": relevant.statement, "confidence": relevant.confidence, "source_id": relevant.source_id}, "incoming": {"memory_id": incoming.id, "statement": incoming.statement, "confidence": incoming.confidence, "source_id": source.id}}, human_approval_required=True)
                db.add(conflict)
                db.add(Relation(user_id=user_id, from_memory_id=incoming.id, to_memory_id=relevant.id, relation_type="MEMORY_CONTRADICTS_MEMORY", label=conflict_type))
    if incoming.attribute == "statement" and decision == "COEXIST" and conflict_type == "UNRELATED":
        reason = "Saved as a note. No clear fact (a subject and a value) was found, so it won't be checked for conflicts. Try a sentence like “The billing API uses PostgreSQL.”"
    if not conflict and conflict_type in {"EXACT_DUPLICATE"}:
        conflict = Conflict(user_id=user_id, existing_memory_id=relevant.id if relevant else None, incoming_memory_id=incoming.id, conflict_type=conflict_type, status="resolved", recommended_decision=decision, reason=reason, confidence=confidence, evidence={"memory_id": incoming.id, "source_id": source.id}, human_approval_required=False, resolution=decision, resolved_at=now)
        db.add(conflict)
    db.add(Activity(user_id=user_id, event_type="memory_processed", message=f"{DECISION_LABELS.get(decision, decision)}: {incoming.entity} — {incoming.attribute}", payload={"memory_id": incoming.id, "decision": decision, "conflict_type": conflict_type, "reason": reason, "affected_memory_ids": [x for x in (relevant.id if relevant else None, incoming.id) if x], "decision_timestamp": now.isoformat(), "confidence": confidence, "human_approval_required": bool(conflict and conflict.human_approval_required), "evidence": conflict.evidence if conflict else {"source_id": source.id, "supporting_text": incoming.supporting_text}}))
    db.flush()
    return {"memory": incoming, "source": source, "decision": decision, "conflict_type": conflict_type, "reason": reason, "conflict": conflict}

