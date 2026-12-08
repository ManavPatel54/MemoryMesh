from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def pytest_addoption(parser):
    parser.addoption("--live-gemini", action="store_true", help="Run the separate real Gemini smoke tests.")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}", ("http://test.local",), ai_mode="mock")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as api:
        yield api


@pytest.fixture
def payload(client):
    source = client.post("/api/sources", json={"title": "Lab notes", "kind": "Note"})
    assert source.status_code == 201
    return {
        "subject": "Atlas", "attribute": "location", "value": "Bengaluru",
        "context": "Office", "confidence": 0.85, "source_ids": [source.json()["id"]],
        "valid_from": "2026-01-01T09:00:00+05:30", "valid_until": "2027-01-01T00:00:00Z",
    }
