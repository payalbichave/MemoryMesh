"""Optional OpenAI extraction assistance. Deterministic rules remain authoritative fallback."""
import json
import logging

import httpx

from ..config import settings
from .memory_engine import normalize_value

logger = logging.getLogger("memorymesh.llm")


def embed_text(text: str) -> list[float] | None:
    if not settings.openai_api_key or settings.embedding_model.lower() in {"", "disabled", "none"}:
        return None
    try:
        response = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
            json={"model": settings.embedding_model, "input": text[:8000], "encoding_format": "float"},
            timeout=8,
        )
        response.raise_for_status()
        vector = response.json()["data"][0]["embedding"]
        if not isinstance(vector, list) or not vector or not all(isinstance(x, (int, float)) for x in vector):
            return None
        return [float(x) for x in vector]
    except Exception as exc:
        logger.info("Optional embedding unavailable (%s)", type(exc).__name__)
        return None


def refine_extraction(statement: str, rule_result: dict) -> dict | None:
    if not settings.openai_api_key:
        return None
    schema = {
        "type": "object",
        "properties": {
            "entity": {"type": "string"},
            "entity_type": {"type": "string"},
            "attribute": {"type": "string"},
            "value": {"type": "string"},
            "context": {"type": "string"},
        },
        "required": ["entity", "entity_type", "attribute", "value", "context"],
        "additionalProperties": False,
    }
    try:
        response = httpx.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
            json={
                "model": settings.openai_model,
                "instructions": (
                    "Extract a single fact explicitly stated by the user. Do not infer dates, sources, or facts. "
                    "Return the entity exactly as written, a concise attribute, and a value copied from the statement. "
                    "Use context 'general' unless a context is explicitly stated. If there is no single explicit fact, "
                    "use attribute 'statement' and the full statement as value."
                ),
                "input": statement,
                "text": {"format": {"type": "json_schema", "name": "memory_fact", "strict": True, "schema": schema}},
                "max_output_tokens": 180,
                "store": False,
            },
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
        output = next(content["text"] for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text")
        fact = json.loads(output)
        # Model output is advisory: accept only entity/value spans grounded in the submitted text.
        low = statement.casefold()
        if fact["entity"].casefold() not in low or fact["value"].casefold() not in low:
            return None
        if not fact["entity"].strip() or not fact["attribute"].strip() or len(fact["value"]) > 1000:
            return None
        fact["context"] = rule_result["context"] if rule_result["context"] != "general" else (fact["context"].strip().lower() or "general")
        fact["effective_date"] = rule_result.get("effective_date")
        fact["normalized_value"] = normalize_value(fact["value"])
        return fact
    except Exception as exc:
        logger.info("Optional extraction refinement unavailable (%s)", type(exc).__name__)
        return None

