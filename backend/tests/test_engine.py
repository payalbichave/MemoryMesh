from datetime import datetime, timezone
from app.services.memory_engine import classify, extract, normalize_value, same_entity, score_confidence


def test_extract_python_temporal_statement():
    fact = extract("Server A migrated to Python 3.12 on December 1, 2026")
    assert fact["entity"] == "Server A"
    assert fact["attribute"] == "programming language version"
    assert fact["value"] == "Python 3.12"
    assert fact["effective_date"] == datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_extract_infers_explicit_context():
    prod = extract("Server A uses Python 3.12 in production", "general")
    test = extract("Server A uses Python 3.10 in the testing environment")
    assert prod["context"] == "production"
    assert test["context"] == "testing"
    assert prod["normalized_value"] != test["normalized_value"]


def test_extraction_runtime_and_compatibility_attributes():
    assert extract("Search API uses Node.js 22")["attribute"] == "runtime version"
    assert extract("Billing API supports Python 3.12")["attribute"] == "runtime compatibility"
    assert extract("Database Cluster B uses PostgreSQL 16")["attribute"] == "database engine"


def test_entity_matching_is_conservative():
    assert same_entity("Server A", "server-a")
    assert not same_entity("Server A", "Server B")


def test_conflict_classification():
    base = {"entity": "Server A", "attribute": "programming language version", "normalized_value": normalize_value("Python 3.10"), "context": "general", "source_type": "user_input"}
    assert classify(base, base) == "EXACT_DUPLICATE"
    assert classify({**base, "normalized_value": "python 3 12", "effective_date": datetime(2026, 12, 1, tzinfo=timezone.utc)}, base) == "TEMPORAL_UPDATE"
    assert classify({**base, "context": "production"}, base) == "CONTEXT_DIFFERENCE"
    assert classify({**base, "normalized_value": "python 3 11"}, base) == "VALUE_CONTRADICTION"
    assert classify({**base, "entity": "Server B"}, base) == "UNRELATED"
    settings = {"entity": "Profile A", "attribute": "supported regions", "normalized_value": "us east eu west", "context": "general"}
    assert classify({**settings, "normalized_value": "us east ap south"}, settings) == "PARTIAL_UPDATE"


def test_confidence_factors_are_bounded_and_explained():
    score, factors = score_confidence(.9, .8, .5, verified=True)
    assert 0 <= score <= 1
    assert factors["source_reliability"] == .9
    assert "formula" in factors
    low, _ = score_confidence(.2, .5, disputed=True)
    assert low < score

