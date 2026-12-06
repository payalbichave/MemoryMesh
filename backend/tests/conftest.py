"""Keep API tests isolated from the developer's persistent demo database."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import database
from app import main as main_module


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'memorymesh-test.db'}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", test_sessions)
    # The lifespan imported this reference before the fixture is activated.
    monkeypatch.setattr(main_module, "engine", test_engine)
    yield
    test_engine.dispose()
