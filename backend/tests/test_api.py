from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from sqlalchemy import delete
from app import database
from app.database import Base
from app.main import app
from app.models import Activity, Conflict, Dependency, Memory, Relation, Source, User


def clean_database():
    Base.metadata.drop_all(database.engine)
    Base.metadata.create_all(database.engine)


def test_memory_temporal_conflict_resolution_graph_and_isolation():
    clean_database()
    with TestClient(app) as client:
        register = client.post("/api/auth/register", json={"email": "one@example.com", "password": "Password!2026", "display_name": "One"})
        assert register.status_code == 201
        headers = {"Authorization": f"Bearer {register.json()['access_token']}"}
        first = client.post("/api/memories", headers=headers, json={"statement": "Server A uses Python 3.10"})
        assert first.status_code == 201, first.text
        second = client.post("/api/memories", headers=headers, json={"statement": "Server A migrated to Python 3.12 on December 1, 2026", "source_name": "Migration ticket", "source_reliability": .95})
        assert second.status_code == 201, second.text
        assert second.json()["decision"] == "REPLACE"
        assert second.json()["memory"]["value"] == "Python 3.12"
        prior = client.get(f"/api/memories/{first.json()['memory']['id']}", headers=headers).json()
        assert prior["status"] == "historical"
        assert prior["valid_to"].startswith("2026-12-01")
        assert prior["valid_from"] is None
        assert prior["valid_from_inferred"] is False
        production = client.post("/api/memories", headers=headers, json={"statement": "Server A uses Python 3.12 in production"}).json()
        testing = client.post("/api/memories", headers=headers, json={"statement": "Server A uses Python 3.10 in the testing environment"}).json()
        historical = client.post("/api/search", headers=headers, json={"question": "Which Python version did Server A use on November 20, 2026?"}).json()
        assert "Python 3.10" in historical["answer"]
        assert all(m["context"] == "general" for m in historical["memories"])
        current = client.post("/api/search", headers=headers, json={"question": "Which Python version does Server A currently use?", "as_of": "2026-12-02T12:00:00Z"}).json()
        assert "Python 3.12" in current["answer"]
        contradiction = client.post("/api/memories", headers=headers, json={"statement": "Server A currently uses Python 3.11", "source_reliability": .55})
        assert contradiction.json()["decision"] == "PENDING"
        production_query = client.post("/api/search", headers=headers, json={"question": "Which Python version does Server A use in production?"}).json()
        testing_query = client.post("/api/search", headers=headers, json={"question": "Which Python version does Server A use in testing?"}).json()
        assert "Python 3.12" in production_query["answer"]
        assert any(memory["id"] == production["memory"]["id"] for memory in production_query["memories"])
        assert "general-context contradiction" in production_query["uncertainty"]
        assert "Python 3.10" in testing_query["answer"]
        assert any(memory["id"] == testing["memory"]["id"] for memory in testing_query["memories"])
        conflicts = client.get("/api/conflicts?status=pending", headers=headers).json()["items"]
        conflict = next(c for c in conflicts if c["incoming_memory"]["id"] == contradiction.json()["memory"]["id"])
        resolved = client.post(f"/api/conflicts/{conflict['id']}/resolve", headers=headers, json={"action": "keep_existing", "note": "No dated evidence"})
        assert resolved.status_code == 200
        assert resolved.json()["resolution"] == "REJECT"
        graph = client.get("/api/graph", headers=headers).json()
        assert any(e["type"] == "MEMORY_SUPERSEDES_MEMORY" for e in graph["edges"])
        assert any(n["type"] == "source" for n in graph["nodes"])
        stats = client.get("/api/dashboard/stats", headers=headers).json()
        assert stats["total_memories"] == 5
        other = client.post("/api/auth/register", json={"email": "two@example.com", "password": "Password!2026"})
        other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
        assert client.get("/api/memories", headers=other_headers).json()["total"] == 0
        assert client.get(f"/api/memories/{first.json()['memory']['id']}", headers=other_headers).status_code == 404


def test_future_update_and_audited_correction():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "time@example.com", "password": "Password!2026"}).json()
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        first = client.post("/api/memories", headers=h, json={"statement": "Worker A uses Python 3.10"}).json()
        future = client.post("/api/memories", headers=h, json={"statement": "Worker A migrated to Python 3.12", "effective_date": "2027-12-01T00:00:00Z"}).json()
        assert future["decision"] == "REPLACE"
        assert future["memory"]["status"] == "future"
        old = client.get(f"/api/memories/{first['memory']['id']}", headers=h).json()
        assert old["status"] == "active"
        initial_valid_time = datetime.fromisoformat(first["memory"]["valid_from"].replace("Z", "+00:00"))
        before = client.post("/api/search", headers=h, json={"question": "Which Python version does Worker A currently use?", "as_of": (initial_valid_time + timedelta(seconds=1)).isoformat()}).json()
        after = client.post("/api/search", headers=h, json={"question": "Which Python version does Worker A use?", "as_of": "2027-12-02T12:00:00Z"}).json()
        assert "Python 3.10" in before["answer"]
        assert "Python 3.12" in after["answer"]
        correction = client.post(f"/api/memories/{first['memory']['id']}/correct", headers=h, json={"value": "Python 3.9", "note": "Verified from inventory"})
        assert correction.status_code == 201
        assert correction.json()["value"] == "Python 3.9"
        detail = client.get(f"/api/memories/{first['memory']['id']}", headers=h).json()
        assert detail["status"] == "corrected"
        assert detail["superseded_by_id"] == correction.json()["id"]


def test_concurrent_duplicate_submission_keeps_one_current_record():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "race@example.com", "password": "Password!2026"}).json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        def submit(_):
            return client.post("/api/memories", headers=headers, json={"statement": "Cache A uses Redis 7"})
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, [1, 2]))
        assert all(r.status_code == 201 for r in results), [r.text for r in results]
        records = client.get("/api/memories", headers=headers).json()["items"]
        assert len(records) == 2
        assert sum(record["status"] == "active" for record in records) == 1
        assert any(r.json()["decision"] == "REJECT" for r in results)


def test_unsupported_upload_and_unavailable_llm_fallback():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "upload@example.com", "password": "Password!2026"}).json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        upload = client.post("/api/upload", headers=headers, files={"file": ("payload.exe", b"no", "application/octet-stream")})
        assert upload.status_code == 415
        health = client.get("/api/health").json()
        assert health["processing_mode"] == "deterministic_rules"
        created = client.post("/api/memories", headers=headers, json={"statement": "A statement without a common fact pattern"})
        assert created.status_code == 201
        assert created.json()["memory"]["extraction_method"] == "deterministic_rules"


def test_text_document_ingestion_keeps_source_location():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "document@example.com", "password": "Password!2026"}).json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        uploaded = client.post("/api/upload", headers=headers, files={"file": ("facts.txt", b"Server D uses Python 3.13\n", "text/plain")})
        assert uploaded.status_code == 201, uploaded.text
        listed = client.get("/api/memories", headers=headers).json()["items"]
        assert listed[0]["source"]["source_type"] == "uploaded_document"
        assert listed[0]["document_location"] == "line 1"


def test_scanned_pdf_ingestion_records_ocr_page_and_source_metadata(monkeypatch):
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "ocr@example.com", "password": "Password!2026"}).json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        monkeypatch.setattr("app.main.extract_pdf_sections", lambda _content: ([("page 1 (OCR)", "Server E uses Python 3.14")], [1], []))
        uploaded = client.post("/api/upload", headers=headers, files={"file": ("scan.pdf", b"pdf bytes", "application/pdf")})
        assert uploaded.status_code == 201, uploaded.text
        result = uploaded.json()
        assert result["ocr_pages"] == [1]
        assert result["warnings"] == []
        memory = client.get("/api/memories", headers=headers).json()["items"][0]
        assert memory["document_location"] == "page 1 (OCR)"
        assert memory["source"]["metadata"]["ocr_pages"] == [1]


def test_duplicate_context_coexistence_provenance_and_dependency():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "graph@example.com", "password": "Password!2026"}).json()
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        prod = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.12 in production"}).json()
        duplicate = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.12 in production"}).json()
        assert duplicate["decision"] == "REJECT"
        test = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.10 in the testing environment"}).json()
        assert test["decision"] == "COEXIST"
        dep = client.post("/api/dependencies", headers=h, json={"parent_memory_id": prod["memory"]["id"], "dependent_memory_id": test["memory"]["id"], "relationship": "runtime compatibility"})
        assert dep.status_code == 201
        assert client.get("/api/dependencies", headers=h).json()["items"][0]["status"] == "active"
        changed = client.post("/api/memories", headers=h, json={"statement": "Server A migrated to Python 3.13", "context": "production", "effective_date": "2027-01-01T00:00:00Z"})
        assert changed.status_code == 201, changed.text
        dependency_id = client.get("/api/dependencies", headers=h).json()["items"][0]["id"]
        needs_review = client.get("/api/dependencies", headers=h).json()["items"][0]
        assert needs_review["status"] == "revalidate"
        reviewed = client.post(f"/api/dependencies/{dependency_id}/revalidate", headers=h, json={"note": "Compatibility confirmed against the runtime change"})
        assert reviewed.status_code == 200
        assert reviewed.json()["status"] == "verified"
        sources = client.get("/api/sources", headers=h).json()["items"]
        assert len(sources) == 4
        assert len(client.get("/api/memories", headers=h).json()["items"]) == 4
        assert client.get("/api/timeline?entity=Server%20A", headers=h).json()["total"] == 4


def test_explicit_entity_alias_canonicalizes_writes_and_search_without_merging_names():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "aliases@example.com", "password": "Password!2026"}).json()
        h = {"Authorization": f"Bearer {auth['access_token']}"}
        original = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.12"}).json()
        alias = client.post("/api/entity-aliases", headers=h, json={"canonical_entity": "Server A", "alias": "Compute One"})
        assert alias.status_code == 201, alias.text
        repeated = client.post("/api/entity-aliases", headers=h, json={"canonical_entity": "server-a", "alias": "Compute One"})
        assert repeated.status_code == 201
        duplicate = client.post("/api/memories", headers=h, json={"statement": "Compute One uses Python 3.12"}).json()
        assert duplicate["decision"] == "REJECT"
        assert duplicate["memory"]["entity"] == "Server A"
        answer = client.post("/api/search", headers=h, json={"question": "Which Python version does Compute One currently use?"}).json()
        assert "Python 3.12" in answer["answer"]
        assert answer["entity"] == "Server A"
        assert answer["memories"][0]["id"] == original["memory"]["id"]

        client.post("/api/memories", headers=h, json={"statement": "Database Node uses PostgreSQL 16"})
        collision = client.post("/api/entity-aliases", headers=h, json={"canonical_entity": "Server A", "alias": "Database Node"})
        assert collision.status_code == 409
        other = client.post("/api/auth/register", json={"email": "alias-other@example.com", "password": "Password!2026"}).json()
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}
        assert client.get("/api/entity-aliases", headers=other_headers).json()["items"] == []
        assert client.delete(f"/api/entity-aliases/{alias.json()['id']}", headers=other_headers).status_code == 404
        assert client.delete(f"/api/entity-aliases/{alias.json()['id']}", headers=h).status_code == 200


def test_partial_update_modify_preserves_and_merges_items():
    clean_database()
    with TestClient(app) as client:
        auth = client.post("/api/auth/register", json={"email": "modify@example.com", "password": "Password!2026"}).json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        first = client.post("/api/memories", headers=headers, json={"statement": "Gateway A has region of us-east, eu-west"}).json()
        second = client.post("/api/memories", headers=headers, json={"statement": "Gateway A has region of us-east, ap-south"}).json()
        assert second["decision"] == "MODIFY"
        assert second["memory"]["status"] == "active"
        assert "us-east" in second["memory"]["value"]
        assert "eu-west" in second["memory"]["value"]
        assert "ap-south" in second["memory"]["value"]
        prior = client.get(f"/api/memories/{first['memory']['id']}", headers=headers).json()
        assert prior["status"] == "historical"


def test_google_oauth_flow_and_demo_workspace_isolation(monkeypatch):
    clean_database()
    from app.config import settings
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    with TestClient(app) as client:
        providers = client.get("/api/auth/providers").json()
        assert providers["email_enabled"] is True
        assert providers["demo_enabled"] is True
        assert providers["google_enabled"] is False
        assert client.get("/api/auth/google/login", follow_redirects=False).status_code == 503

        monkeypatch.setattr(settings, "google_client_id", "test-client-id")
        monkeypatch.setattr(settings, "google_client_secret", "test-client-secret")
        login_redirect = client.get("/api/auth/google/login", follow_redirects=False)
        assert login_redirect.status_code == 302
        location = login_redirect.headers["location"]
        assert "accounts.google.com/o/oauth2/v2/auth" in location
        from urllib.parse import parse_qs, urlparse
        state = parse_qs(urlparse(location).query)["state"][0]

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self._payload

        monkeypatch.setattr("app.main.httpx.post", lambda *a, **kw: FakeResponse({"access_token": "google-access-token"}))
        monkeypatch.setattr("app.main.httpx.get", lambda *a, **kw: FakeResponse({"sub": "google-user-123", "email": "alice.google@example.com", "email_verified": True, "name": "Alice Google"}))

        cb = client.get(f"/api/auth/google/callback?code=authcode&state={state}", follow_redirects=False)
        assert cb.status_code == 302
        oauth_code = parse_qs(urlparse(cb.headers["location"]).query)["oauth_code"][0]

        exchanged = client.post("/api/auth/google/exchange", json={"code": oauth_code})
        assert exchanged.status_code == 200
        g_data = exchanged.json()
        assert g_data["user"]["email"] == "alice.google@example.com"
        assert g_data["user"]["auth_provider"] == "google"
        assert g_data["user"]["is_demo"] is False
        # One-time code cannot be reused
        assert client.post("/api/auth/google/exchange", json={"code": oauth_code}).status_code == 401
        # Google-only user cannot log in with empty password
        assert client.post("/api/auth/login", json={"email": "alice.google@example.com", "password": "anypassword"}).status_code == 401

        g_headers = {"Authorization": f"Bearer {g_data['access_token']}"}
        client.post("/api/memories", headers=g_headers, json={"statement": "Gateway X uses Go 1.23"})

        demo = client.post("/api/auth/demo")
        assert demo.status_code == 200, demo.text
        demo_data = demo.json()
        assert demo_data["user"]["is_demo"] is True
        assert demo_data["user"]["email"] == "demo@memorymesh.com"
        demo_headers = {"Authorization": f"Bearer {demo_data['access_token']}"}
        # Demo workspace is isolated from Google user's records and vice versa
        demo_memories = client.get("/api/memories", headers=demo_headers).json()["items"]
        assert all(m["entity"] != "Gateway X" for m in demo_memories)
        g_memories = client.get("/api/memories", headers=g_headers).json()["items"]
        assert len(g_memories) == 1 and g_memories[0]["entity"] == "Gateway X"



