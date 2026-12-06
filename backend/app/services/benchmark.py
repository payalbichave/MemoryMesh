"""Reproducible accuracy benchmark: MemoryMesh versus naive memory strategies.

Each scenario feeds statements in order, then asks questions with a known correct
answer. Everything runs in a throwaway in-memory database with the deterministic
engine only, so results are identical on every run and never touch real data.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from ..database import Base
from ..models import Memory, User
from ..schemas import MemoryCreate
from .baselines import Note, latest_matching_note, top_keyword_match
from .processor import process_memory
from .retrieval import answer_question


@dataclass
class Question:
    text: str
    expect: list[str]  # every string must appear in a correct answer
    forbid: list[str] = field(default_factory=list)  # none may appear
    as_of: datetime | None = None


@dataclass
class Scenario:
    id: str
    title: str
    category: str
    summary: str
    statements: list[str]
    questions: list[Question]


DISPUTE = "disputed"

SCENARIOS: list[Scenario] = [
    Scenario(
        "dated-upgrade", "Dated upgrade", "Temporal update",
        "A server is upgraded on a known date. The old version must become history, not the answer.",
        ["Server Atlas uses Python 3.10.", "Server Atlas upgraded to Python 3.12 on March 4, 2026."],
        [
            Question("Which Python version does Server Atlas use?", ["3.12"], ["3.10"]),
            Question("Which Python version did Server Atlas use previously?", ["3.10"], ["3.12"]),
            Question("Which Python version did Server Atlas use on February 1, 2026?", ["3.10"], ["3.12"]),
        ],
    ),
    Scenario(
        "late-arriving-history", "Late-arriving history", "Temporal update",
        "An older fact is recorded after the newer one. Recency of recording must not decide what is current.",
        ["Server Borealis upgraded to Python 3.12 on May 10, 2026.", "Server Borealis migrated to Python 3.11 on January 15, 2026."],
        [
            Question("Which Python version does Server Borealis use?", ["3.12"], ["3.11"]),
            Question("Which Python version did Server Borealis use on February 20, 2026?", ["3.11"], ["3.12"]),
        ],
    ),
    Scenario(
        "environment-scope", "Environment scope", "Context",
        "Production and testing run different versions. Both are true at once.",
        ["Orion uses Python 3.12 in production.", "Orion uses Python 3.10 in testing."],
        [
            Question("Which Python version does Orion use in production?", ["3.12"], ["3.10"]),
            Question("Which Python version does Orion use in testing?", ["3.10"], ["3.12"]),
        ],
    ),
    Scenario(
        "undated-contradiction", "Undated contradiction", "Conflict",
        "Two sources disagree and nothing says which is newer. The honest answer is that it is disputed.",
        ["The billing database is MySQL.", "The billing database is PostgreSQL."],
        [Question("What database does the billing database use?", [DISPUTE, "MySQL", "PostgreSQL"])],
    ),
    Scenario(
        "department-conflict", "Conflicting HR records", "Conflict",
        "Two notes put an employee in different departments with no date.",
        ["Employee Meera Iyer works in the Finance department.", "Employee Meera Iyer works in the Legal department."],
        [Question("Which department does Employee Meera Iyer work in?", [DISPUTE, "Finance", "Legal"])],
    ),
    Scenario(
        "duplicate", "Repeated fact", "Duplicate",
        "The same fact arrives twice. It should be stored once and still answered correctly.",
        ["The payments service uses Node 20.", "The payments service uses Node 20."],
        [Question("What runtime does the payments service use?", ["Node 20"])],
    ),
    Scenario(
        "relocation", "Relocation", "Temporal update",
        "A person moves city on a known date.",
        ["Priya Nair lives in Pune.", "Priya Nair relocated to Bangalore on June 1, 2026."],
        [
            Question("Where does Priya Nair live?", ["Bangalore"], ["Pune"]),
            Question("Where did Priya Nair live previously?", ["Pune"], ["Bangalore"]),
        ],
    ),
    Scenario(
        "future-change", "Scheduled change", "Temporal update",
        "A migration is scheduled for a future date. It must not be reported as current yet.",
        ["Server Cygnus uses Python 3.11.", "Server Cygnus will migrate to Python 3.13 on December 1, 2099."],
        [
            Question("Which Python version does Server Cygnus use?", ["3.11"], ["3.13"]),
            Question("Which Python version will Server Cygnus use on December 2, 2099?", ["3.13"], ["3.11"]),
        ],
    ),
    Scenario(
        "role-change", "Role change", "Temporal update",
        "A promotion is recorded with its date.",
        ["Arjun Rao works as a Data Analyst.", "Arjun Rao works as a Data Scientist since April 1, 2026."],
        [Question("What role does Arjun Rao work as?", ["Data Scientist"], ["Analyst"])],
    ),
    Scenario(
        "noise", "Unrelated noise", "Retrieval",
        "Unrelated facts about similar-sounding entities must not leak into the answer.",
        ["Server Delta uses Python 3.9.", "Server Delta Backup uses Python 3.12.", "Server Echo uses Python 3.11."],
        [Question("Which Python version does Server Delta use?", ["3.9"], ["3.12", "3.11"])],
    ),
    Scenario(
        "mixed-attributes", "Several facts about one server", "Retrieval",
        "A server has an operating system and a runtime. Asking about one must not return the other.",
        ["Server Foxtrot uses Ubuntu 22.04.", "Server Foxtrot uses Python 3.12.", "Server Foxtrot runs PostgreSQL 16."],
        [
            Question("Which operating system does Server Foxtrot use?", ["Ubuntu"], ["Python"]),
            Question("What database does Server Foxtrot run?", ["PostgreSQL"], ["Ubuntu"]),
        ],
    ),
    Scenario(
        "scoped-upgrade", "Upgrade in one environment", "Context",
        "Production is upgraded on a date; testing keeps its own version.",
        ["Orion API uses Python 3.12 in production.", "Orion API uses Python 3.10 in testing.", "Orion API upgraded to Python 3.13 in production on August 1, 2026."],
        [
            Question("Which Python version does Orion API use in production?", ["3.13"], ["3.12", "3.10"]),
            Question("Which Python version does Orion API use in testing?", ["3.10"], ["3.13"]),
        ],
    ),
    Scenario(
        "contradiction-after-update", "Contradiction after an update", "Conflict",
        "After a dated upgrade, an undated note claims a different version. That must be flagged, not silently accepted.",
        ["Server Golf uses Python 3.10.", "Server Golf upgraded to Python 3.12 on April 2, 2026.", "Server Golf uses Python 3.9."],
        [Question("Which Python version does Server Golf use?", [DISPUTE, "3.12", "3.9"])],
    ),
]


def _expected_label(q: Question) -> str:
    if DISPUTE in q.expect:
        return "Say it is disputed: " + " vs ".join(e for e in q.expect if e != DISPUTE)
    return " and ".join(q.expect)


def _correct(answer: str, q: Question) -> bool:
    low = answer.lower()
    return all(e.lower() in low for e in q.expect) and not any(f.lower() in low for f in q.forbid)


STRATEGIES = {
    "memorymesh": "MemoryMesh",
    "latest_note": "Latest matching note",
    "top_match": "Best keyword match",
}


@lru_cache(maxsize=1)
def run_benchmark() -> dict:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    results = []
    totals = {k: 0 for k in STRATEGIES}
    by_category: dict[str, dict] = {}
    try:
        for index, scenario in enumerate(SCENARIOS):
            user = User(email=f"bench-{index}@memorymesh.local", password_hash="", display_name="Benchmark", auth_provider="local", settings={})
            db.add(user)
            db.flush()
            for statement in scenario.statements:
                process_memory(db, user.id, MemoryCreate(statement=statement, source_type="benchmark", source_name=scenario.title), use_llm=False)
            db.commit()
            stored = db.query(Memory).filter(Memory.user_id == user.id).order_by(Memory.id).all()
            notes = [Note(id=m.id, statement=m.statement, order=i) for i, m in enumerate(stored)]
            for q in scenario.questions:
                mm = answer_question(db, user.id, q.text, q.as_of, use_llm=False)["answer"]
                latest = latest_matching_note(q.text, notes)
                top = top_keyword_match(q.text, notes)
                answers = {
                    "memorymesh": mm,
                    "latest_note": latest.statement if latest else "No matching note.",
                    "top_match": top.statement if top else "No matching note.",
                }
                correct = {k: _correct(v, q) for k, v in answers.items()}
                for k, ok in correct.items():
                    totals[k] += int(ok)
                cat = by_category.setdefault(scenario.category, {"questions": 0, **{k: 0 for k in STRATEGIES}})
                cat["questions"] += 1
                for k, ok in correct.items():
                    cat[k] += int(ok)
                results.append({
                    "scenario_id": scenario.id,
                    "scenario": scenario.title,
                    "category": scenario.category,
                    "question": q.text,
                    "expected": _expected_label(q),
                    "answers": answers,
                    "correct": correct,
                })
    finally:
        db.close()
        engine.dispose()
    count = len(results)
    return {
        "question_count": count,
        "scenario_count": len(SCENARIOS),
        "strategies": [{"id": k, "label": v, "correct": totals[k], "accuracy": round(totals[k] / count, 3) if count else 0} for k, v in STRATEGIES.items()],
        "categories": [{"category": c, **v} for c, v in by_category.items()],
        "scenarios": [{"id": s.id, "title": s.title, "category": s.category, "summary": s.summary, "statements": s.statements} for s in SCENARIOS],
        "results": results,
        "generated_at": datetime.now(timezone.utc),
        "method": "Deterministic engine only; isolated in-memory database; no external AI calls.",
    }
