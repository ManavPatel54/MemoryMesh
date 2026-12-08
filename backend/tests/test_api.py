from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.main import create_app
from app.models import Entity


def test_health_and_cors(client):
    response = client.get("/api/health", headers={"Origin": "http://test.local"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
    assert response.headers["access-control-allow-origin"] == "http://test.local"
    assert "access-control-allow-origin" not in client.get(
        "/api/health", headers={"Origin": "http://other.local"}
    ).headers


def test_create_and_list_sources(client):
    assert client.get("/api/sources").json() == []
    response = client.post("/api/sources", json={
        "title": " Meeting notes ", "kind": "Document", "reference": "Archive 3",
    })
    assert response.status_code == 201
    source = response.json()
    assert UUID(source["id"]).version == 4
    assert source["title"] == "Meeting notes"
    assert source["reference"] == "Archive 3"
    assert client.get("/api/sources").json() == [source]


def test_memory_round_trip_and_history(client, payload):
    assert client.get("/api/memories").json() == []
    extra = client.post("/api/sources", json={"title": "Directory", "kind": "Document"}).json()
    payload["source_ids"].append(extra["id"])
    response = client.post("/api/memories", json=payload)
    assert response.status_code == 201
    first = response.json()
    for field in ("subject", "attribute", "value", "context", "confidence", "valid_until"):
        assert first[field] == payload[field]
    assert set(first["source_ids"]) == set(payload["source_ids"])
    assert first["valid_from"] == "2026-01-01T03:30:00Z"
    assert first["status"] == "ACTIVE"
    assert first["created_at"] and first["updated_at"]
    second = client.post("/api/memories", json={**payload, "value": "Pune"}).json()
    assert first["id"] != second["id"]
    assert first["entity_id"] == second["entity_id"]
    assert client.get(f"/api/memories/{first['id']}").json() == first
    assert client.get("/api/memories").json() == [second, first]


@pytest.mark.parametrize("change", [
    {"subject": " "}, {"attribute": ""}, {"value": []}, {"context": " "},
    {"confidence": 1.1}, {"confidence": -0.1}, {"confidence": True},
    {"source_ids": []}, {"source_ids": ["invalid"]},
    {"valid_from": "2026-01-01T00:00:00"},
    {"valid_until": "2025-01-01T00:00:00Z"}, {"valid_until": "2026-01-01T03:30:00Z"},
    {"status": "SUPERSEDED"}, {"unexpected": "private input"},
])
def test_invalid_memory(client, payload, change):
    response = client.post("/api/memories", json={**payload, **change})
    assert response.status_code == 422
    assert "private input" not in response.text
    assert client.get("/api/memories").json() == []


def test_missing_or_duplicate_source_rolls_back(client, payload):
    for extra in (str(uuid4()), payload["source_ids"][0]):
        response = client.post("/api/memories", json={
            **payload, "source_ids": [*payload["source_ids"], extra],
        })
        assert response.status_code == 422
    assert client.get("/api/memories").json() == []
    with client.app.state.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(Entity)) == 0
        assert conn.scalar(text("PRAGMA foreign_keys")) == 1


@pytest.mark.parametrize("data", [
    {"title": "", "kind": "Note"}, {"title": "A", "kind": " "},
    {"title": "A", "kind": "Note", "raw_text": "private input"},
])
def test_invalid_source(client, data):
    response = client.post("/api/sources", json=data)
    assert response.status_code == 422
    assert "private input" not in response.text
    assert client.get("/api/sources").json() == []


def test_missing_memory(client):
    response = client.get(f"/api/memories/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Memory not found."
    assert client.get("/api/memories/bad-id").status_code == 422


def test_database_survives_restart(settings):
    with TestClient(create_app(settings)) as first:
        source = first.post("/api/sources", json={"title": "Manual note", "kind": "Note"}).json()
        result = first.post("/api/memories", json={
            "subject": "Atlas", "attribute": "owner", "value": "Alex",
            "confidence": 1, "source_ids": [source["id"]],
        })
        assert result.status_code == 201
        memory = result.json()
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get("/api/sources").json() == [source]
        assert restarted.get(f"/api/memories/{memory['id']}").json() == memory
        assert restarted.get("/api/memories").json() == [memory]
