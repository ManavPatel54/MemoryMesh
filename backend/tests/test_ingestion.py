from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.models.ingestion import Embedding, Submission
from app.services.providers import ProviderError
from app.services.semantic import cosine


def submit(client, sentence, title="Log", **extra):
    payload = {"text": sentence, "source": {"title": title, "kind": "Note", "reference": title}, **extra}
    result = client.post("/api/ingest", json=payload)
    assert result.status_code == 200, result.text
    return result.json()


def test_multiple_and_grounded_unknowns(client):
    body = "  Server A uses Python 3.10 in production. Server B uses SQLite.\nUnclear.  "
    result = submit(client, body)
    first, second = result["extracted_facts"]
    assert (first["subject"], first["attribute"], first["value"], first["context"]) == ("Server A", "python_version", "3.10", "production")
    assert second["valid_from"] is None and second["context"] is None
    assert result["provider_mode"] == "mock" and result["warnings"] and result["processing_ms"] > 0
    assert first["evidence"] in body
    with client.app.state.engine.connect() as conn:
        assert conn.scalar(select(Submission.original_text)) == body
    assert body not in client.get("/api/ingestion/history").text


def test_duplicate_evidence_and_idempotency(client):
    original = submit(client, "Server A uses Python 3.10.")
    second = submit(client, "The Python version on SERVER-A is 3.10.", "Release report")
    first = original["extracted_facts"][0]
    fact = second["extracted_facts"][0]
    assert second["duplicate_memories"] == [first["memory_id"]]
    assert "Exact match" in fact["explanation"]
    assert fact["confidence_factors"]["corroboration"] == 0.05
    assert fact["confidence"] > first["confidence"]
    repeated = client.post("/api/ingest", json={"text": fact["evidence"], "source_id": fact["source_id"]}).json()
    assert repeated == {**second, "replayed": True}
    provenance = client.get(f"/api/memories/{first['memory_id']}/sources").json()
    assert len(provenance["sources"]) == len(provenance["evidence"]) == 2
    assert {e["excerpt"] for e in provenance["evidence"]} == {first["evidence"], fact["evidence"]}
    assert len(client.get("/api/ingestion/history").json()) == 2


def test_semantic_duplicate_and_distinct_host(client):
    initial = submit(client, "Server A uses Postgres.")
    same = submit(client, "The database on Server-A is PostgreSQL.", "Other")
    assert initial["created_memories"] == same["duplicate_memories"]
    assert "Semantic match" in same["extracted_facts"][0]["explanation"]
    separate = submit(client, "Server AA uses PostgreSQL.")
    assert separate["created_memories"] and not separate["potential_conflicts"]


def test_scope_period_and_pending_conflict(client):
    a = submit(client, "Server A uses Python 3.10 in production from 2025-01-01 until 2026-01-01.")
    same_value_later = submit(client, "Server A uses Python 3.10 in production from 2026-01-01.")
    different_context = submit(client, "Server A uses Python 3.11 in staging from 2025-01-01.")
    assert not different_context["potential_conflicts"] and same_value_later["created_memories"]
    changed = submit(client, "Server A uses Python 3.11 in production from 2026-01-01.")
    assert len(changed["potential_conflicts"]) == 1
    assert changed["extracted_facts"][0]["outcome"] == "potential_conflict"
    rows = client.get("/api/conflicts").json()
    assert rows[0]["existing_memory_id"] == same_value_later["created_memories"][0]
    assert client.get("/api/memories/" + changed["created_memories"][0]).json()["status"] == "DISPUTED"
    assert client.get("/api/memories/" + a["created_memories"][0]).json()["status"] == "ACTIVE"
    corroborate = submit(client, "Server A uses Python 3.11 in production from 2026-01-01.", "Other")
    assert corroborate["duplicate_memories"] and len(client.get("/api/conflicts").json()) == 1


def test_manual_memory_search_and_filtered_index(client, payload):
    manual = client.post("/api/memories", json=payload).json()
    submit(client, "Server A uses Python 3.10.")
    query = {"query": "Atlas office location", "subject": " atlas ", "attribute": "Location"}
    hits = client.post("/api/memories/search", json=query).json()
    assert [r["memory"]["id"] for r in hits["results"]] == [manual["id"]]
    assert hits["dimensions"] == 128
    assert client.get(f"/api/memories/{manual['id']}/sources").json()["evidence"] == []
    assert not client.post("/api/memories/search", json={**query, "subject": "Atlas-2"}).json()["results"]


def test_incompatible_vectors_are_never_compared(client):
    receipt = submit(client, "Server A uses Python 3.10.")
    with client.app.state.engine.begin() as conn:
        from uuid import UUID
        id = UUID(receipt["created_memories"][0])
        conn.execute(Embedding.__table__.insert(), [
            {"memory_id": id, "model": receipt["embedding_model"], "dimensions": 2, "vector": [1, 0]},
            {"memory_id": id, "model": "other", "dimensions": 128, "vector": [0]*128},
        ])
    result = client.post("/api/memories/search", json={"query": "Python", "min_similarity": 0})
    assert result.status_code == 200 and len(result.json()["results"]) == 1


def test_cosine():
    assert cosine([1, 0], [0, 1]) == 0
    assert cosine([2, 0], [5, 0]) == 1
    for invalid in ([0], [0, 0], [float("nan"), 1]):
        with pytest.raises(ValueError):
            cosine([1, 0], invalid)


def test_replay_after_restart(settings):
    with TestClient(create_app(settings)) as client:
        receipt = submit(client, "Server A uses Python 3.10.", effective_from="2025-01-01")
        assert receipt["extracted_facts"][0]["valid_from"].startswith("2025-01-01")
    with TestClient(create_app(settings)) as client:
        assert submit(client, "Server A uses Python 3.10.", effective_from="2025-01-01") == {**receipt, "replayed": True}
        assert client.get("/api/ingestion/history").json()[0]["submission_id"] == receipt["submission_id"]


def test_concurrent_retries(client):
    with ThreadPoolExecutor(2) as pool:
        receipts = list(pool.map(lambda _: submit(client, "Server A uses SQLite."), range(2)))
    assert receipts[0]["submission_id"] == receipts[1]["submission_id"]
    assert len(client.get("/api/memories").json()) == len(client.get("/api/sources").json()) == 1


def test_rollback_after_first_fact(client, monkeypatch):
    from app.services import semantic
    original = semantic.store_vector
    def fail_second(db, provider, memory_id, text, vector):
        if db.scalar(select(Embedding.memory_id)) is not None:
            raise ProviderError("Simulated write interruption.")
        original(db, provider, memory_id, text, vector)
    monkeypatch.setattr(semantic, "store_vector", fail_second)
    result = client.post("/api/ingest", json={"text": "Server A uses SQLite. Server B uses SQLite.",
                         "source": {"title": "Log", "kind": "Note"}})
    assert result.status_code == 502
    for route in ("sources", "memories", "ingestion/history", "conflicts"):
        assert client.get("/api/" + route).json() == []


def test_unsupported_ungrounded_and_invalid_input(client, monkeypatch):
    from app.schemas.ingestion import Extraction
    extracted = Extraction(facts=[{"subject":"Server A","attribute":"version","value":"4.5","evidence":"Server A uses Python 3.10."}])
    monkeypatch.setattr(client.app.state.providers.extraction, "extract", lambda _: (extracted, []))
    receipt = submit(client, "Server A uses Python 3.10.")
    assert receipt["warnings"] and not receipt["created_memories"]
    assert client.post("/api/ingest", json={"text":"hello", "source_id":str(uuid4())}).status_code == 422
    assert client.post("/api/ingest", json={"text":" "}).status_code == 422


def test_evidence_from_same_citation_does_not_add_independence(client):
    submit(client, "Server A uses SQLite.")
    receipt = submit(client, "The database on Server A is SQLite.", "Copy",
                     source={"title":"Copy", "kind":"Note", "reference":"Log"})
    assert receipt["extracted_facts"][0]["confidence_factors"]["corroboration"] == 0


def test_coordinated_clauses_and_negative_statement(client):
    receipt = submit(client, "Server A uses SQLite and Server B uses MySQL. Server C might use Postgres.")
    assert [f["subject"] for f in receipt["extracted_facts"]] == ["Server A", "Server B"]
    assert receipt["warnings"]
