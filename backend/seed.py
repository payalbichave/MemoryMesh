"""Repeatable demonstration bootstrap; creates records through the real memory processor."""
from datetime import datetime, timezone
from sqlalchemy import delete, select
from app.database import Base, SessionLocal, engine
from app.models import Activity, Conflict, Dependency, EntityAlias, Memory, Relation, Source, User
from app.schemas import MemoryCreate
from app.security import hash_password
from app.services.processor import process_memory

DEMO_EMAIL = "demo@memorymesh.com"
DEMO_PASSWORD = "MemoryMesh!2026"
# Bump when the sample data changes; older demo workspaces are rebuilt on the next demo sign-in.
DEMO_SEED_VERSION = 2


def _stamp_record(db, result: dict, when: datetime, prev_act_id: int):
    mem = result["memory"]
    mem.recorded_at = when
    if mem.valid_from is not None:
        mem.valid_from = when
    if mem.source is not None:
        mem.source.recorded_at = when
    conflict = result.get("conflict")
    if conflict is not None:
        conflict.created_at = when
    latest_acts = db.scalars(
        select(Activity)
        .where(Activity.user_id == mem.user_id, Activity.id > prev_act_id)
        .order_by(Activity.id.asc())
    ).all()
    for act in latest_acts:
        act.created_at = when


def add(
    db,
    user,
    statement,
    *,
    when: datetime,
    source_type="user_input",
    source_name=None,
    source_reference=None,
    reliability=0.75,
    context=None,
    effective_date=None,
):
    prev_act_id = db.scalar(select(Activity.id).where(Activity.user_id == user.id).order_by(Activity.id.desc()).limit(1)) or 0
    payload = MemoryCreate(
        statement=statement,
        source_type=source_type,
        source_name=source_name,
        source_reference=source_reference,
        source_reliability=reliability,
        context=context,
        effective_date=effective_date,
    )
    result = process_memory(db, user.id, payload)
    _stamp_record(db, result, when, prev_act_id)
    db.commit()
    return result["memory"]


def reset_demo_for_db(db) -> User:
    """Reset ONLY the demo@memorymesh.com workspace; never modifies real user data."""
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user:
        db.execute(delete(Activity).where(Activity.user_id == user.id))
        db.execute(delete(Dependency).where(Dependency.user_id == user.id))
        db.execute(delete(Relation).where(Relation.user_id == user.id))
        db.execute(delete(Conflict).where(Conflict.user_id == user.id))
        db.execute(delete(EntityAlias).where(EntityAlias.user_id == user.id))
        db.execute(delete(Memory).where(Memory.user_id == user.id))
        db.execute(delete(Source).where(Source.user_id == user.id))
        user.settings = {**(user.settings or {}), "demo_seeded": False}
        db.commit()
    return seed_demo_for_db(db)


def seed_demo_for_db(db) -> User:
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user and (user.settings or {}).get("demo_seeded"):
        if (user.settings or {}).get("demo_seed_version", 1) >= DEMO_SEED_VERSION:
            return user
        return reset_demo_for_db(db)
    if not user:
        user = User(
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            display_name="Demo workspace",
            auth_provider="demo",
            settings={},
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    wed_1 = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
    wed_2 = datetime(2026, 12, 2, 11, 15, tzinfo=timezone.utc)
    thu_1 = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
    thu_2 = datetime(2026, 12, 3, 14, 20, tzinfo=timezone.utc)
    fri_1 = datetime(2026, 12, 4, 9, 45, tzinfo=timezone.utc)
    fri_2 = datetime(2026, 12, 4, 16, 10, tzinfo=timezone.utc)
    sat_1 = datetime(2026, 12, 5, 10, 30, tzinfo=timezone.utc)
    sat_2 = datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)

    # WEDNESDAY
    py_prod = add(
        db,
        user,
        "The MemoryMesh project uses Python 3.10.",
        when=wed_1,
        context="production",
        source_type="user_input",
        source_name="Wednesday engineering kickoff",
        source_reference="notes://kickoff/wednesday",
        reliability=0.84,
    )
    backend_fast = add(
        db,
        user,
        "The MemoryMesh backend uses FastAPI.",
        when=wed_2,
        context="production",
        source_type="external_reference",
        source_name="Backend architecture spec",
        source_reference="spec://backend/fastapi",
        reliability=0.92,
    )

    # WEDNESDAY – baseline for a dated upgrade (shows a historical version)
    add(
        db,
        user,
        "The staging server uses Python 3.11.",
        when=wed_2,
        source_type="external_reference",
        source_name="Staging environment inventory",
        source_reference="ops://inventory/staging",
        reliability=0.86,
    )

    # THURSDAY – Conflict 1 (Python 3.10 vs Python 3.12 in production)
    add(
        db,
        user,
        "The MemoryMesh project uses Python 3.12.",
        when=thu_1,
        context="production",
        source_type="external_reference",
        source_name="Thursday runtime upgrade note",
        source_reference="changelog://runtime/thursday",
        reliability=0.91,
    )
    frontend_react = add(
        db,
        user,
        "The MemoryMesh frontend is developed using React.",
        when=thu_2,
        context="production",
        source_type="external_reference",
        source_name="Frontend architecture spec",
        source_reference="spec://frontend/react",
        reliability=0.93,
    )

    # FRIDAY – Coexistence (testing Python 3.10 + Tailwind CSS)
    add(
        db,
        user,
        "The testing environment uses Python 3.10.",
        when=fri_1,
        context="testing",
        source_type="external_reference",
        source_name="QA environment matrix",
        source_reference="qa://matrix/friday",
        reliability=0.88,
    )
    add(
        db,
        user,
        "The frontend uses Tailwind CSS.",
        when=fri_2,
        context="production",
        source_type="external_reference",
        source_name="UI styling inventory",
        source_reference="spec://frontend/styling",
        reliability=0.89,
    )

    # SATURDAY – Dated upgrade: closes the Python 3.11 record and keeps it as history
    add(
        db,
        user,
        "The staging server upgraded to Python 3.12 on December 5, 2026.",
        when=sat_1,
        source_type="external_reference",
        source_name="Staging upgrade ticket",
        source_reference="ops://tickets/staging-python-312",
        reliability=0.9,
    )

    # SATURDAY – Conflict 2 (MongoDB vs PostgreSQL)
    add(
        db,
        user,
        "The production database is MongoDB.",
        when=sat_1,
        context="production",
        source_type="user_input",
        source_name="Saturday infra checklist",
        source_reference="ops://checklist/saturday",
        reliability=0.72,
    )
    add(
        db,
        user,
        "The production database has been migrated to PostgreSQL.",
        when=sat_2,
        context="production",
        source_type="external_reference",
        source_name="Saturday database migration log",
        source_reference="ops://migration/postgres",
        reliability=0.94,
    )

    db.add(
        Dependency(
            user_id=user.id,
            parent_memory_id=py_prod.id,
            dependent_memory_id=backend_fast.id,
            relationship="backend runtime depends on project Python version",
        )
    )
    db.add(
        Dependency(
            user_id=user.id,
            parent_memory_id=frontend_react.id,
            dependent_memory_id=backend_fast.id,
            relationship="frontend client integrates with FastAPI endpoints",
        )
    )

    user.settings = {**(user.settings or {}), "demo_seeded": True, "demo_seed_version": DEMO_SEED_VERSION}
    db.commit()
    print(f"Demo data initialized for {DEMO_EMAIL} (10 chronological records, 1 historical version, 2 pending conflicts)")
    return user


def main():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if existing and (existing.settings or {}).get("demo_seeded") and (existing.settings or {}).get("demo_seed_version", 1) >= DEMO_SEED_VERSION:
            print(f"Demo already initialized for {DEMO_EMAIL}; no duplicate records created.")
            return
        seed_demo_for_db(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
