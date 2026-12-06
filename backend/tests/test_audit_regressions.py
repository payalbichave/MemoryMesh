"""Regression tests for faults found in the December 2026 security and QA audit."""
from io import BytesIO

from fastapi.testclient import TestClient

from app import database
from app.database import Base
from app.main import _hits, app


def clean_database():
    Base.metadata.drop_all(database.engine)
    Base.metadata.create_all(database.engine)
    _hits.clear()
    from app import main as main_module
    main_module._failed_logins.clear()


def headers_for(client: TestClient, email: str) -> dict:
    r = client.post("/api/auth/register", json={"email": email, "password": "Password!2026"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def add(client, h, statement, **extra):
    r = client.post("/api/memories", headers=h, json={"statement": statement, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_unknown_sort_field_is_rejected_not_a_server_error():
    clean_database()
    with TestClient(app, raise_server_exceptions=False) as c:
        h = headers_for(c, "sort@example.com")
        for bad in ("__init__", "source", "metadata_json", "user_id"):
            assert c.get(f"/api/memories?sort={bad}", headers=h).status_code == 422
        assert c.get("/api/memories?sort=confidence&order=asc", headers=h).status_code == 200
        assert c.get("/api/memories?order=sideways", headers=h).status_code == 422


def test_reserved_demo_email_cannot_be_registered():
    clean_database()
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"email": "Demo@MemoryMesh.com", "password": "Password!2026"})
        assert r.status_code == 403


def test_settings_cannot_spoof_demo_flag_or_store_huge_blobs():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "settings@example.com")
        r = c.put("/api/settings", headers=h, json={"settings": {"demo_seeded": True, "theme": "dark"}})
        assert r.status_code == 200
        assert "demo_seeded" not in r.json()["settings"]
        assert c.get("/api/auth/me", headers=h).json()["is_demo"] is False
        assert c.put("/api/settings", headers=h, json={"settings": {"x": "y" * 50_000}}).status_code == 413
        assert c.put("/api/settings", headers=h, json={"display_name": "   "}).status_code == 422


def test_demo_seed_flag_survives_settings_update():
    clean_database()
    with TestClient(app) as c:
        token = c.post("/api/auth/demo").json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        before = c.get("/api/memories?page_size=200", headers=h).json()["total"]
        assert c.put("/api/settings", headers=h, json={"settings": {}}).status_code == 200
        c.post("/api/auth/demo")
        assert c.get("/api/memories?page_size=200", headers=h).json()["total"] == before


def test_oversized_memory_metadata_is_rejected():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "meta@example.com")
        r = c.post("/api/memories", headers=h, json={"statement": "Acme uses Postgres.", "metadata": {"blob": "z" * 20_000}})
        assert r.status_code == 422


def test_blank_values_are_rejected_for_corrections_and_conflict_edits():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "blank@example.com")
        m = add(c, h, "Orion uses Redis.")
        assert c.post(f"/api/memories/{m['memory']['id']}/correct", headers=h, json={"value": "   "}).status_code == 422
        conflict = add(c, h, "Orion uses MySQL.")
        assert conflict["conflict_id"]
        r = c.post(f"/api/conflicts/{conflict['conflict_id']}/resolve", headers=h, json={"action": "modify_existing", "modified_value": "  "})
        assert r.status_code == 422


def test_superseded_or_archived_memories_cannot_be_corrected_again():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "correct@example.com")
        mid = add(c, h, "Vega uses Redis.")["memory"]["id"]
        first = c.post(f"/api/memories/{mid}/correct", headers=h, json={"value": "Valkey"})
        assert first.status_code == 201 and first.json()["status"] == "active"
        again = c.post(f"/api/memories/{mid}/correct", headers=h, json={"value": "KeyDB"})
        assert again.status_code == 409
        new_id = first.json()["id"]
        assert c.post(f"/api/memories/{new_id}/archive", headers=h).status_code == 200
        assert c.post(f"/api/memories/{new_id}/correct", headers=h, json={"value": "KeyDB"}).status_code == 409


def test_archiving_existing_memory_closes_its_conflict_and_is_not_resurrected():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "archive@example.com")
        old = add(c, h, "Lyra uses Redis.")["memory"]["id"]
        incoming = add(c, h, "Lyra uses MySQL.")
        assert incoming["conflict_id"]
        assert c.post(f"/api/memories/{old}/archive", headers=h).status_code == 200
        conflict = next(x for x in c.get("/api/conflicts", headers=h).json()["items"] if x["id"] == incoming["conflict_id"])
        assert conflict["status"] == "resolved"
        assert conflict["incoming_memory"]["status"] == "active"
        assert c.get(f"/api/memories/{old}", headers=h).json()["status"] == "archived"


def test_dependency_cycles_are_rejected():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "cycle@example.com")
        a = add(c, h, "Vega uses Go.")["memory"]["id"]
        b = add(c, h, "Nova uses Rust.")["memory"]["id"]
        d = add(c, h, "Kite uses Java.")["memory"]["id"]
        assert c.post("/api/dependencies", headers=h, json={"parent_memory_id": a, "dependent_memory_id": b}).status_code == 201
        assert c.post("/api/dependencies", headers=h, json={"parent_memory_id": b, "dependent_memory_id": d}).status_code == 201
        r = c.post("/api/dependencies", headers=h, json={"parent_memory_id": d, "dependent_memory_id": a})
        assert r.status_code == 422


def test_repeated_failed_logins_lock_the_account_temporarily():
    clean_database()
    with TestClient(app) as c:
        headers_for(c, "victim@example.com")
        codes = [c.post("/api/auth/login", json={"email": "victim@example.com", "password": f"wrong-{i}"}).status_code for i in range(12)]
        assert codes[:10] == [401] * 10
        assert codes[10] == 429
        # Even the correct password is refused while locked.
        assert c.post("/api/auth/login", json={"email": "victim@example.com", "password": "Password!2026"}).status_code == 429
        # Other accounts are unaffected.
        headers_for(c, "other@example.com")
        assert c.post("/api/auth/login", json={"email": "other@example.com", "password": "Password!2026"}).status_code == 200


def test_oversized_login_password_is_rejected_cheaply():
    clean_database()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"email": "x@example.com", "password": "p" * 5000}).status_code == 422


def test_upload_reports_truncation_and_reads_non_utf8_text():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "upload@example.com")
        body = "\n".join(f"Service{i} uses Tool{i}." for i in range(120)).encode()
        r = c.post("/api/upload", headers=h, files={"file": ("many.txt", body, "text/plain")})
        assert r.status_code == 201
        assert r.json()["statements_processed"] == 100
        assert any("100" in w for w in r.json()["warnings"])
        latin = "Café Nova uses Postgres.".encode("cp1252")
        r = c.post("/api/upload", headers=h, files={"file": ("latin.txt", latin, "text/plain")})
        assert r.status_code == 201, r.text
        utf16 = "Delta uses Redis.".encode("utf-16")
        r = c.post("/api/upload", headers=h, files={"file": ("u16.txt", utf16, "text/plain")})
        assert r.status_code == 201, r.text


def test_upload_context_is_validated_with_a_clear_message():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "ctx@example.com")
        r = c.post("/api/upload?context=" + "c" * 300, headers=h, files={"file": ("c.txt", b"Zeta uses Java.", "text/plain")})
        assert r.status_code == 422
        assert "context" in r.text.lower()


def test_security_headers_are_present():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert "referrer-policy" in r.headers


def test_google_callback_requires_the_browser_that_started_login(monkeypatch):
    clean_database()
    from app.config import settings
    from app.security import create_oauth_state
    monkeypatch.setattr(settings, "google_client_id", "id")
    monkeypatch.setattr(settings, "google_client_secret", "secret")
    with TestClient(app) as attacker:
        # A state minted for someone else's browser must not be accepted without the matching cookie.
        forged_state = create_oauth_state("someone-elses-nonce")
        r = attacker.get(f"/api/auth/google/callback?code=x&state={forged_state}", follow_redirects=False)
        assert r.status_code == 302
        assert "auth_error=state" in r.headers["location"]


def test_auth_errors_are_sent_as_codes_not_free_text(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "google_client_id", "id")
    monkeypatch.setattr(settings, "google_client_secret", "secret")
    with TestClient(app) as c:
        r = c.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
        assert "auth_error=cancelled" in r.headers["location"]


def test_generic_uses_statement_is_labelled_technology_not_runtime_version():
    from app.services.memory_engine import extract
    assert extract("The frontend uses Tailwind CSS")["attribute"] == "technology"
    assert extract("Search API uses Node.js 22")["attribute"] == "runtime version"
    assert extract("Billing uses Java")["attribute"] == "runtime version"


def test_two_technologies_for_the_same_entity_still_conflict():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "tech@example.com")
        add(c, h, "The frontend uses Tailwind CSS.")
        second = add(c, h, "The frontend uses Bootstrap.")
        assert second["decision"] == "PENDING"


def test_demo_has_a_historical_version_and_dated_conflicts():
    clean_database()
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {c.post('/api/auth/demo').json()['access_token']}"}
        items = c.get("/api/memories?page_size=200", headers=h).json()["items"]
        assert any(m["status"] == "historical" for m in items)
        conflicts = c.get("/api/conflicts", headers=h).json()["items"]
        assert conflicts and all(x["created_at"].startswith("2026-12-0") for x in conflicts)
        answer = c.post("/api/search", headers=h, json={"question": "What Python version did the staging server use previously?"}).json()["answer"]
        assert "Python 3.11" in answer


def test_outdated_demo_workspace_is_rebuilt_on_next_demo_sign_in():
    clean_database()
    from app.database import SessionLocal
    from app.models import User
    import seed
    with TestClient(app) as c:
        c.post("/api/auth/demo")
        db = database.SessionLocal()
        user = db.query(User).filter(User.email == seed.DEMO_EMAIL).one()
        user.settings = {"demo_seeded": True, "demo_seed_version": 1}
        db.commit()
        db.close()
        h = {"Authorization": f"Bearer {c.post('/api/auth/demo').json()['access_token']}"}
        assert c.get("/api/settings", headers=h).json()["settings"].get("demo_seed_version") == seed.DEMO_SEED_VERSION
        assert c.get("/api/memories?page_size=200", headers=h).json()["total"] == 10


def test_answers_and_activity_are_readable():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "readable@example.com")
        add(c, h, "The staging server uses Python 3.11.")
        add(c, h, "The staging server uses Python 3.11.")
        answer = c.post("/api/search", headers=h, json={"question": "Which Python version does the staging server use?"}).json()["answer"]
        assert answer == "The staging server's programming language version is Python 3.11."
        messages = [a["message"] for a in c.get("/api/activity", headers=h).json()["items"]]
        assert any(m.startswith("Duplicate not stored:") for m in messages)
        assert any(m.startswith("Saved:") for m in messages)
        assert not any(m.startswith(("REJECT", "COEXIST", "PENDING")) for m in messages)
