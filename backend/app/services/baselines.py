"""Naive memory strategies that MemoryMesh is compared against.

They model what most chat-memory systems do: store every note, then answer from
the note that best matches the question. Neither looks at effective dates,
contexts, or open conflicts.
"""
import re
from dataclasses import dataclass

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "do", "does", "did", "what", "which", "who", "when",
    "where", "how", "of", "in", "on", "for", "to", "and", "or", "it", "its", "use", "uses", "used",
    "using", "currently", "now", "today", "version", "previously", "before", "as", "at", "by", "with",
    "this", "that", "there", "has", "have", "had", "be", "been",
}


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9.+#-]*", text.lower())
    return {w.rstrip(".") for w in words if w.rstrip(".") not in STOPWORDS}


@dataclass
class Note:
    id: int
    statement: str
    order: int  # insertion order: higher is more recent


def _best(question: str, notes: list[Note]) -> list[tuple[int, Note]]:
    wanted = tokens(question)
    scored = [(len(wanted & tokens(n.statement)), n) for n in notes]
    top = max((s for s, _ in scored), default=0)
    return [(s, n) for s, n in scored if s == top and s > 0]


def latest_matching_note(question: str, notes: list[Note]) -> Note | None:
    """Recency wins: the most recently stored note among the best keyword matches."""
    best = _best(question, notes)
    return max((n for _, n in best), key=lambda n: n.order, default=None)


def top_keyword_match(question: str, notes: list[Note]) -> Note | None:
    """Plain retrieval: the single best keyword match, ties broken by first stored."""
    best = _best(question, notes)
    return min((n for _, n in best), key=lambda n: n.order, default=None)
