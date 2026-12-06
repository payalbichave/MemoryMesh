"""Memory chat, the accuracy benchmark, and the engine fixes the benchmark exposed."""
from fastapi.testclient import TestClient

from app import database
from app.database import Base
from app.main import _hits, app
from app.services.chat import is_question, split_statements
from app.services.memory_engine import extract


def clean_database():
    Base.metadata.drop_all(database.engine)
    Base.metadata.create_all(database.engine)
    _hits.clear()


def headers_for(c: TestClient, email: str) -> dict:
    r = c.post("/api/auth/register", json={"email": email, "password": "Password!2026"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def say(c, h, message):
    r = c.post("/api/chat", headers=h, json={"message": message})
    assert r.status_code == 200, r.text
    return r.json()


def test_question_detection_and_statement_splitting():
    assert is_question("Which Python version does Atlas use?")
    assert is_question("what does the frontend use")
    assert not is_question("Atlas uses Python 3.12.")
    assert split_statements("Remember that Atlas uses Python 3.12. Billing uses Redis.") == ["Atlas uses Python 3.12.", "Billing uses Redis."]


def test_chat_learns_answers_with_citations_and_flags_contradictions():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "chat@example.com")
        learned = say(c, h, "The billing API uses Redis.")
        assert learned["mode"] == "learned"
        assert learned["outcomes"][0]["decision"] == "COEXIST"
        assert learned["reply"].startswith("Remembered:")

        clash = say(c, h, "The billing API uses MySQL.")
        outcome = clash["outcomes"][0]
        assert outcome["decision"] == "PENDING" and outcome["conflict_id"]
        assert outcome["existing"]["value"] == "Redis"
        assert "Which one is correct?" in clash["reply"]

        again = say(c, h, "The billing API uses MySQL.")
        assert again["outcomes"][0]["decision"] == "REJECT"
        pending = [x for x in c.get("/api/conflicts?status=pending", headers=h).json()["items"]]
        assert len(pending) == 1

        answer = say(c, h, "What database does the billing API use?")
        assert answer["mode"] == "answer"
        assert "disputed" in answer["reply"].lower()
        assert {x["value"] for x in answer["citations"]} == {"Redis", "MySQL"}
        assert answer["baseline"]["differs"] is True


def test_chat_dated_update_keeps_history():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "history@example.com")
        say(c, h, "Server Atlas uses Python 3.10.")
        update = say(c, h, "Server Atlas upgraded to Python 3.12 on March 4, 2026.")
        assert update["outcomes"][0]["decision"] == "REPLACE"
        assert update["outcomes"][0]["replaced"]["value"] == "Python 3.10"
        prev = say(c, h, "Which Python version did Server Atlas use previously?")
        assert "3.10" in prev["reply"]
        assert prev["baseline"]["differs"] is True


def test_chat_requires_auth_and_rejects_blank():
    clean_database()
    with TestClient(app) as c:
        assert c.post("/api/chat", json={"message": "hello there"}).status_code == 401
        h = headers_for(c, "blank-chat@example.com")
        assert c.post("/api/chat", headers=h, json={"message": "   "}).status_code == 422


def test_benchmark_is_isolated_and_beats_naive_baselines():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "bench@example.com")
        body = c.get("/api/benchmark", headers=h).json()
        acc = {s["id"]: s["accuracy"] for s in body["strategies"]}
        assert body["question_count"] >= 20
        assert acc["memorymesh"] >= 0.95
        assert acc["memorymesh"] - max(acc["latest_note"], acc["top_match"]) >= 0.3
        # The benchmark never writes into the caller's workspace.
        assert c.get("/api/memories", headers=h).json()["total"] == 0


def test_late_arriving_history_does_not_replace_current_value():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "late@example.com")
        say(c, h, "Server Borealis upgraded to Python 3.12 on May 10, 2026.")
        late = say(c, h, "Server Borealis migrated to Python 3.11 on January 15, 2026.")
        assert late["outcomes"][0]["decision"] == "HISTORY"
        assert late["outcomes"][0]["memory"]["status"] == "historical"
        now = say(c, h, "Which Python version does Server Borealis use?")
        assert "3.12" in now["reply"] and "3.11" not in now["reply"]


def test_dates_are_kept_out_of_values_and_future_tense_is_understood():
    assert extract("Priya Nair relocated to Bangalore on June 1, 2026")["value"] == "Bangalore"
    assert extract("Arjun Rao works as a Data Scientist since April 1, 2026")["value"] == "Data Scientist"
    future = extract("Server Cygnus will migrate to Python 3.13 on December 1, 2099")
    assert future["value"] == "Python 3.13" and future["effective_date"].year == 2099
    assert extract("Our standup is at 10am")["attribute"] == "schedule"


def test_question_without_environment_prefers_general_fact_and_mentions_others():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "envpref@example.com")
        say(c, h, "Payments API uses Python 3.10.")
        say(c, h, "Payments API upgraded to Python 3.12 on November 20, 2026.")
        c.post("/api/memories", headers=h, json={"statement": "Payments API uses Python 3.11.", "context": "testing"})
        reply = say(c, h, "Which Python version does Payments API use?")["reply"]
        assert reply.startswith("Payments API's programming language version is Python 3.12.")
        assert "In testing, it is Python 3.11." in reply
        assert "3.11" in say(c, h, "Which Python version does Payments API use in testing?")["reply"]


def test_leading_article_does_not_split_an_entity():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "article@example.com")
        say(c, h, "Billing Gateway uses Python 3.10.")
        clash = say(c, h, "The Billing Gateway uses Python 3.12.")
        assert clash["outcomes"][0]["decision"] == "PENDING"
        assert "disputed" in say(c, h, "Which Python version does Billing Gateway use?")["reply"].lower()


def test_owner_statements_and_questions():
    clean_database()
    with TestClient(app) as c:
        h = headers_for(c, "owner@example.com")
        say(c, h, "The Billing Gateway uses Python 3.12.")
        learned = say(c, h, "The Billing Gateway owner is Ananya Rao.")
        assert learned["outcomes"][0]["memory"]["attribute"] == "owner"
        reply = say(c, h, "Who is the Billing Gateway owner?")["reply"]
        assert "Ananya Rao" in reply and "Python" not in reply
