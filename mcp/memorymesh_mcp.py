"""MemoryMesh MCP server: lets Claude or any MCP-capable agent use MemoryMesh as long-term memory.

Every write goes through MemoryMesh's decision engine, so an agent cannot silently overwrite a fact:
duplicates are skipped, dated changes keep history, and contradictions are held for review.

Configuration (environment variables):
  MEMORYMESH_URL       Backend URL, default http://localhost:8000
  MEMORYMESH_TOKEN     A bearer token, or
  MEMORYMESH_EMAIL     and MEMORYMESH_PASSWORD to sign in. If none are set, the demo workspace is used.
"""
import os
from typing import Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

BASE_URL = os.environ.get("MEMORYMESH_URL", "http://localhost:8000").rstrip("/")
_token: str | None = os.environ.get("MEMORYMESH_TOKEN") or None

server = MCPServer(
    name="memorymesh",
    instructions=(
        "MemoryMesh is conflict-aware long-term memory. Call `recall` before answering questions about people, "
        "projects or systems the user has mentioned before. Call `remember` when the user states a fact worth keeping; "
        "include an effective date when the user gives one. If `remember` reports a conflict, ask the user which value "
        "is correct and then call `resolve_conflict`. Never present a disputed fact as settled."
    ),
)


def _client() -> httpx.Client:
    global _token
    if not _token:
        email, password = os.environ.get("MEMORYMESH_EMAIL"), os.environ.get("MEMORYMESH_PASSWORD")
        if email and password:
            r = httpx.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=15)
        else:
            r = httpx.post(f"{BASE_URL}/api/auth/demo", timeout=30)
        r.raise_for_status()
        _token = r.json()["access_token"]
    return httpx.Client(base_url=BASE_URL, headers={"Authorization": f"Bearer {_token}"}, timeout=30)


def _call(method: str, path: str, **kwargs) -> dict:
    with _client() as client:
        r = client.request(method, path, **kwargs)
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = r.text
        raise RuntimeError(f"MemoryMesh returned {r.status_code}: {detail}")
    return r.json()


def _fact(m: dict) -> str:
    scope = f" ({m['context']})" if m.get("context") and m["context"] != "general" else ""
    return f"#{m['id']} {m['entity']} · {m['attribute']}{scope}: {m['value']} [{m['status']}]"


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def recall(question: str, as_of: str | None = None) -> str:
    """Answer a question from verified memory. Optionally pass `as_of` (ISO date) for a point-in-time answer.
    Returns the answer, the supporting memories with sources, and whether the facts are disputed."""
    body = {"question": question, **({"as_of": as_of} if as_of else {})}
    r = _call("POST", "/api/search", json=body)
    lines = [r["answer"]]
    if r.get("uncertainty"):
        lines.append(f"Caution: {r['uncertainty']}")
    sources = {s.get("source_id"): s.get("name") for s in r.get("sources", []) if isinstance(s, dict)}
    for m in r.get("memories", [])[:6]:
        src = sources.get(m.get("source_id"))
        lines.append(f"- {_fact(m)}" + (f" — source: {src}" if src else ""))
    return "\n".join(lines)


@server.tool()
def remember(
    statement: str,
    context: str | None = None,
    effective_date: str | None = None,
    source_name: str | None = None,
    source_reliability: float = 0.75,
) -> str:
    """Store a fact through MemoryMesh's decision engine. Use one clear sentence, e.g. "The billing API uses PostgreSQL".
    Pass `effective_date` (ISO date) when the user says when it became true, and `context` such as production or testing.
    The result says whether it was saved, replaced an older value (kept as history), skipped as a duplicate,
    or held for review because it contradicts an existing fact."""
    body = {
        "statement": statement,
        "source_type": "agent",
        "source_name": source_name or "AI agent via MCP",
        "source_reliability": max(0.0, min(1.0, source_reliability)),
    }
    if context:
        body["context"] = context
    if effective_date:
        body["effective_date"] = effective_date
    r = _call("POST", "/api/memories", json=body)
    m = r["memory"]
    text = f"Decision: {r['decision']} ({r['conflict_type']}). {r['reason']}\nStored as {_fact(m)}"
    if r.get("conflict_id"):
        text += f"\nConflict #{r['conflict_id']} is open. Ask the user which value is correct, then call resolve_conflict."
    return text


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def list_conflicts() -> str:
    """List contradictions waiting for a human decision, with both claims and their sources."""
    r = _call("GET", "/api/conflicts", params={"status": "pending"})
    if not r["items"]:
        return "No open conflicts."
    out = []
    for c in r["items"]:
        old, new = c.get("existing_memory"), c.get("incoming_memory")
        def source(m: dict | None) -> str:
            return ((m or {}).get("source") or {}).get("name") or "unknown source"

        existing = f"{_fact(old)} from {source(old)}" if old else "none"
        out.append(f"Conflict #{c['id']} ({c['conflict_type']}): existing {existing}; incoming {_fact(new)} from {source(new)}")
    return "\n".join(out)


@server.tool()
def resolve_conflict(
    conflict_id: int,
    action: Literal["accept_new", "keep_existing", "keep_both", "modify_existing"],
    corrected_value: str | None = None,
    note: str | None = None,
) -> str:
    """Record the user's decision on a conflict. Only call this after the user has chosen.
    `modify_existing` sets `corrected_value` as the current fact and keeps the old one as history."""
    body = {"action": action, "note": note or "Resolved by AI agent on the user's instruction"}
    if action == "modify_existing":
        body["modified_value"] = corrected_value
    r = _call("POST", f"/api/conflicts/{conflict_id}/resolve", json=body)
    return f"Conflict #{r['id']} resolved ({r['resolution']}). Current: {_fact(r['memory'])}"


@server.tool(annotations=ToolAnnotations(readOnlyHint=True))
def memory_history(memory_id: int) -> str:
    """Show every version of a fact over time, oldest first, with validity dates."""
    r = _call("GET", f"/api/memories/{memory_id}/history")
    rows = []
    for m in r["items"]:
        start = (m.get("valid_from") or "unknown")[:10]
        end = (m.get("valid_to") or "ongoing")[:10]
        rows.append(f"{start} → {end}: {_fact(m)}")
    return "\n".join(rows) or "No history found."


if __name__ == "__main__":
    server.run()
