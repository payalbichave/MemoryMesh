from datetime import datetime, timedelta, timezone
from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient
from jose import jwt

from app import database
from app.config import settings
from app.database import Base
from app.main import _hits, app
from app.services.memory_engine import classify, extract


def clean_database():
    Base.metadata.drop_all(database.engine)
    Base.metadata.create_all(database.engine)
    _hits.clear()


def register_and_headers(client: TestClient, email: str, name: str = "Tester") -> dict:
    r = client.post("/api/auth/register", json={"email": email, "password": "Password!2026", "display_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_natural_language_contradictions_enter_conflict_detection():
    # Unit checks for the exact real-world sentences tested by users/judges
    e1 = extract("Employee Rahul Sharma works in the IT department")
    e2 = extract("Employee Rahul Sharma works in the Finance department")
    assert e1["entity"] == "Employee Rahul Sharma"
    assert e1["attribute"] == "department"
    assert e1["value"] == "IT department"
    assert e2["entity"] == "Employee Rahul Sharma"
    assert e2["attribute"] == "department"
    assert e2["value"] == "Finance department"
    assert classify({**e2, "source_type": "user_input"}, {**e1, "source_type": "user_input"}) == "VALUE_CONTRADICTION"

    f1 = extract("i m focusing on java")
    f2 = extract("i m learning python today")
    assert f1["entity"] == "User"
    assert f1["attribute"] == "current focus"
    assert f2["entity"] == "User"
    assert f2["attribute"] == "current focus"
    assert classify({**f2, "source_type": "user_input"}, {**f1, "source_type": "user_input"}) == "VALUE_CONTRADICTION"

    clean_database()
    with TestClient(app) as client:
        h = register_and_headers(client, "judge1@example.com", "Judge One")

        r1 = client.post("/api/memories", headers=h, json={"statement": "Employee Rahul Sharma works in the IT department"})
        r2 = client.post("/api/memories", headers=h, json={"statement": "Employee Rahul Sharma works in the Finance department"})
        assert r1.status_code == 201 and r2.status_code == 201
        assert r2.json()["decision"] == "PENDING"
        assert r2.json()["memory"]["status"] == "disputed"

        r3 = client.post("/api/memories", headers=h, json={"statement": "i m focusing on java"})
        r4 = client.post("/api/memories", headers=h, json={"statement": "i m learning python today"})
        assert r3.status_code == 201 and r4.status_code == 201
        assert r4.json()["decision"] == "PENDING"

        r5 = client.post("/api/memories", headers=h, json={"statement": "The MemoryMesh project is currently under development."})
        r6 = client.post("/api/memories", headers=h, json={"statement": "The MemoryMesh project has been completed."})
        assert r5.status_code == 201 and r6.status_code == 201
        assert r6.json()["decision"] == "PENDING"
        assert r6.json()["memory"]["status"] == "disputed"

        r7 = client.post("/api/memories", headers=h, json={"statement": "Priya's monthly salary is ₹35,000"})
        r8 = client.post("/api/memories", headers=h, json={"statement": "Priya's monthly salary is ₹45,000"})
        assert r7.status_code == 201 and r8.status_code == 201
        assert r8.json()["decision"] == "PENDING"
        assert r8.json()["memory"]["status"] == "disputed"

        conflicts = client.get("/api/conflicts?status=pending", headers=h).json()["items"]
        assert len(conflicts) == 4

        q_dept = client.post("/api/search", headers=h, json={"question": "Which department does Employee Rahul Sharma work in?"}).json()
        assert "disputed" in q_dept["answer"].lower()
        assert "IT department" in q_dept["answer"] and "Finance department" in q_dept["answer"]

        q_user = client.post("/api/search", headers=h, json={"question": "What am I focusing on?"}).json()
        assert "disputed" in q_user["answer"].lower()


def test_dependency_revalidation_on_conflict_accept_and_correction_cleanup():
    clean_database()
    with TestClient(app) as client:
        h = register_and_headers(client, "lifecycle@example.com")
        base = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.10"}).json()["memory"]
        dep_target = client.post("/api/memories", headers=h, json={"statement": "Billing API supports Python 3.10"}).json()["memory"]
        dep = client.post("/api/dependencies", headers=h, json={"parent_memory_id": base["id"], "dependent_memory_id": dep_target["id"], "relationship": "depends on"}).json()

        conflict_mem = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.12"}).json()
        assert conflict_mem["decision"] == "PENDING"

        # Resolving via accept_new supersedes base -> must flag dependent memory as revalidate
        resolved = client.post(f"/api/conflicts/{conflict_mem['conflict_id']}/resolve", headers=h, json={"action": "accept_new", "note": "Confirmed"}).json()
        assert resolved["resolution"] == "REPLACE"
        deps = client.get("/api/dependencies", headers=h).json()["items"]
        assert deps[0]["status"] == "revalidate"

        # Submitting duplicate of now-active Python 3.12 must still REJECT cleanly
        dup = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.12"}).json()
        assert dup["decision"] == "REJECT"

        # Create another disputed memory and archive it -> pending conflict closes automatically
        disp = client.post("/api/memories", headers=h, json={"statement": "Server A uses Python 3.11"}).json()
        assert disp["decision"] == "PENDING"
        client.post(f"/api/memories/{disp['memory']['id']}/archive", headers=h)
        assert client.get("/api/conflicts?status=pending", headers=h).json()["total"] == 0


def test_security_idor_jwt_tampering_sqli_and_input_validation(monkeypatch):
    clean_database()
    with TestClient(app) as client:
        h_a = register_and_headers(client, "attacker@example.com", "User A")
        h_b = register_and_headers(client, "victim@example.com", "User B")

        victim_m1 = client.post("/api/memories", headers=h_b, json={"statement": "Server V uses Python 3.10"}).json()["memory"]
        victim_m2 = client.post("/api/memories", headers=h_b, json={"statement": "Server V uses Python 3.11"}).json()
        victim_dep = client.post("/api/dependencies", headers=h_b, json={"parent_memory_id": victim_m1["id"], "dependent_memory_id": victim_m2["memory"]["id"], "relationship": "test"}).json()

        # Cross-user IDOR attempts must all fail with 404
        assert client.get(f"/api/memories/{victim_m1['id']}", headers=h_a).status_code == 404
        assert client.get(f"/api/memories/{victim_m1['id']}/history", headers=h_a).status_code == 404
        assert client.post(f"/api/memories/{victim_m1['id']}/correct", headers=h_a, json={"value": "hacked"}).status_code == 404
        assert client.post(f"/api/memories/{victim_m1['id']}/archive", headers=h_a).status_code == 404
        assert client.post(f"/api/conflicts/{victim_m2['conflict_id']}/resolve", headers=h_a, json={"action": "accept_new"}).status_code == 404
        assert client.delete(f"/api/dependencies/{victim_dep['id']}", headers=h_a).status_code == 404
        assert client.post(f"/api/dependencies/{victim_dep['id']}/revalidate", headers=h_a, json={"note": "x"}).status_code == 404

        # Forged / expired JWT rejection
        forged = jwt.encode({"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)}, "wrong-secret", algorithm="HS256")
        assert client.get("/api/memories", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
        assert client.get("/api/memories", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
        assert client.get("/api/memories").status_code == 401

        # Input validation & temporal bounds
        assert client.post("/api/memories", headers=h_a, json={"statement": "    "}).status_code == 422
        assert client.post(
            "/api/memories",
            headers=h_a,
            json={
                "statement": "Server X uses Python 3.12",
                "effective_date": "2026-12-10T00:00:00Z",
                "effective_end": "2026-12-01T00:00:00Z",
            },
        ).status_code == 422
        assert client.post("/api/dependencies", headers=h_a, json={"parent_memory_id": 1, "dependent_memory_id": 1}).status_code == 422

        # SQL injection-like payloads stay harmlessly parameterized
        sqli = client.post("/api/memories", headers=h_a, json={"statement": "Server X'; DROP TABLE memories; -- uses Python 3.12"})
        assert sqli.status_code == 201
        assert client.get("/api/memories?q=' OR 1=1 --", headers=h_a).status_code == 200
        assert client.get("/api/memories", headers=h_b).json()["total"] == 2

        # Corrupted DOCX upload returns 422
        bad_docx = client.post("/api/upload", headers=h_a, files={"file": ("corrupt.docx", b"not-a-zip", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
        assert bad_docx.status_code == 422

        # Google OAuth rejects unverified email & invalid CSRF state
        monkeypatch.setattr(settings, "google_client_id", "cid")
        monkeypatch.setattr(settings, "google_client_secret", "csec")
        bad_state_cb = client.get("/api/auth/google/callback?code=abc&state=forged", follow_redirects=False)
        assert bad_state_cb.status_code == 302
        assert "auth_error=" in bad_state_cb.headers["location"]


def test_ai_memory_search_partial_entity_and_keyword_fallback():
    clean_database()
    with TestClient(app) as client:
        h = register_and_headers(client, "searcher@example.com", "Search User")
        client.post("/api/memories", headers=h, json={"statement": "Employee Rahul Sharma works in the Finance department"}).raise_for_status()
        client.post("/api/memories", headers=h, json={"statement": "Billing API uses PostgreSQL 16"}).raise_for_status()

        # Partial entity token ("Rahul" instead of full "Employee Rahul Sharma")
        r_partial = client.post("/api/search", headers=h, json={"question": "Where does Rahul work?"})
        assert r_partial.status_code == 200
        body_partial = r_partial.json()
        assert "Finance" in body_partial["answer"]
        assert len(body_partial["memories"]) >= 1

        # Keyword search across stored records ("PostgreSQL")
        r_kw = client.post("/api/search", headers=h, json={"question": "PostgreSQL"})
        assert r_kw.status_code == 200
        body_kw = r_kw.json()
        assert "Billing API" in body_kw["answer"]
        assert len(body_kw["memories"]) >= 1

        # General summary query
        r_all = client.post("/api/search", headers=h, json={"question": "Show all stored memories"})
        assert r_all.status_code == 200
        assert len(r_all.json()["memories"]) >= 2

        # Resolved conflict: current query must NOT return superseded historical statement
        client.post("/api/memories", headers=h, json={"statement": "User activity logs are permanently retained."}).raise_for_status()
        c_resp = client.post("/api/memories", headers=h, json={"statement": "User activity logs are automatically deleted after 90 days."}).json()
        assert c_resp["decision"] == "PENDING"
        client.post(f"/api/conflicts/{c_resp['conflict_id']}/resolve", headers=h, json={"action": "accept_new"}).raise_for_status()

        r_cur = client.post("/api/search", headers=h, json={"question": "after how many days user activities is deleted?"}).json()
        assert "90 days" in r_cur["answer"]
        assert "permanently retained" not in r_cur["answer"]
        assert len(r_cur["memories"]) == 1

        r_prev = client.post("/api/search", headers=h, json={"question": "what were user activities previously?"}).json()
        assert "permanently retained" in r_prev["answer"]


def test_rahul_priya_conflicts_duplicates_coexistence_and_resolution():
    clean_database()
    with TestClient(app) as client:
        h = register_and_headers(client, "workflow@example.com", "Workflow Tester")

        # 1. Rahul (IT vs HR) with mixed phrasing -> PENDING conflict
        r_it = client.post("/api/memories", headers=h, json={"statement": "Rahul works in IT."}).json()
        r_hr = client.post("/api/memories", headers=h, json={"statement": "Rahul works in the HR department."}).json()
        assert r_it["memory"]["entity"] == "Rahul"
        assert r_it["memory"]["attribute"] == "department"
        assert r_hr["memory"]["entity"] == "Rahul"
        assert r_hr["memory"]["attribute"] == "department"
        assert r_hr["decision"] == "PENDING"
        assert r_hr["memory"]["status"] == "disputed"

        # 2. Priya (Mumbai vs Pune) with mixed phrasing -> PENDING conflict
        p_mum = client.post("/api/memories", headers=h, json={"statement": "Priya stays in Mumbai."}).json()
        p_pune = client.post("/api/memories", headers=h, json={"statement": "Priya moved to Pune."}).json()
        assert p_mum["memory"]["entity"] == "Priya"
        assert p_mum["memory"]["attribute"] == "location"
        assert p_pune["memory"]["entity"] == "Priya"
        assert p_pune["memory"]["attribute"] == "location"
        assert p_pune["decision"] == "PENDING"
        assert p_pune["memory"]["status"] == "disputed"

        # Verify both conflicts persisted in DB
        pending = client.get("/api/conflicts?status=pending", headers=h).json()["items"]
        assert len(pending) == 2

        # 3. Resolve Rahul conflict via accept_new -> IT becomes historical, HR becomes active
        res_rahul = client.post(
            f"/api/conflicts/{r_hr['conflict_id']}/resolve",
            headers=h,
            json={"action": "accept_new", "note": "HR transfer confirmed"},
        ).json()
        assert res_rahul["resolution"] == "REPLACE"

        # Duplicate after resolution -> REJECT
        dup_rahul = client.post("/api/memories", headers=h, json={"statement": "Rahul works in HR."}).json()
        assert dup_rahul["decision"] == "REJECT"
        assert dup_rahul["memory"]["status"] == "rejected"

        # 4. Resolve Priya conflict via accept_new -> Mumbai becomes historical, Pune becomes active
        res_priya = client.post(
            f"/api/conflicts/{p_pune['conflict_id']}/resolve",
            headers=h,
            json={"action": "accept_new", "note": "Relocated to Pune"},
        ).json()
        assert res_priya["resolution"] == "REPLACE"

        # Search confirms active Pune for Priya before testing-context coexistence
        q_priya_gen = client.post("/api/search", headers=h, json={"question": "Where does Priya live?"}).json()
        assert "Pune" in q_priya_gen["answer"]

        # Contextual coexistence -> COEXIST in testing
        coexist_priya = client.post(
            "/api/memories",
            headers=h,
            json={"statement": "Priya lives in Bangalore in testing."},
        ).json()
        assert coexist_priya["decision"] == "COEXIST"
        assert coexist_priya["memory"]["context"] == "testing"
        assert coexist_priya["memory"]["status"] == "active"

        # Search confirms active HR for Rahul and testing-scoped Bangalore for Priya
        q_rahul = client.post("/api/search", headers=h, json={"question": "Which department does Rahul work in?"}).json()
        assert "HR" in q_rahul["answer"]
        q_priya_test = client.post("/api/search", headers=h, json={"question": "Where does Priya live in testing?"}).json()
        assert "Bangalore" in q_priya_test["answer"]
