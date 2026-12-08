"""Opt-in live Developer API checks. Ordinary test runs consume no quota."""
import pytest

from app.config import Settings
from app.services.gemini import GeminiProvider

@pytest.fixture
def real_gemini(request):
    if not request.config.getoption("--live-gemini"):
        pytest.skip("Opt in to a real Gemini request with --live-gemini")
    settings = Settings.load()
    if settings.ai_mode != "gemini" or not settings.api_key:
        pytest.fail("Live smoke tests require AI_MODE=gemini and GEMINI_API_KEY.")
    return GeminiProvider(settings)


def test_live_generation(real_gemini):
    passage = "Server A uses Python 3.10 in production."
    result, _ = real_gemini.extract(passage)
    assert any(f.value == "3.10" and f.subject == "Server A" and f.evidence in passage for f in result.facts)


def test_live_embedding(real_gemini):
    vector, = real_gemini.embed(["Server A Python version 3.10"])
    assert len(vector) == real_gemini.dimensions and any(vector)


@pytest.mark.parametrize("statements",[
    ("uses Java 17 in production.","upgraded from Java 17 to Java 21 in production."),
    ("uses Java 17 in production.","uses Java 21 in production."),
    ("uses Java 17 in production.","uses Java 21 in testing."),
    ("uses Python 3.10 in production.","officially migrated from Python 3.10 to Python 3.12 in production."),
    ("works as a Software Developer at Cedar Labs.","was officially promoted from Software Developer to Team Lead at Cedar Labs.")
])
def test_live_transition_workflow(real_gemini, tmp_path, statements):
    from dataclasses import replace
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from app.main import create_app

    settings = replace(real_gemini.settings, database_url="sqlite:///"+(tmp_path/"live.sqlite").as_posix())
    subject = "Finch " + uuid4().hex[:8]
    second = {"uses Java 21 in production.":"DISPUTED","uses Java 21 in testing.":"COEXIST"}.get(statements[1],"REPLACE")
    attribute = ("role" if "Developer" in statements[0] else
                 "python_version" if "Python" in statements[0] else "java_version")
    target_ids = []
    with TestClient(create_app(settings)) as client:
        for day, statement, action in [
            ("2026-01-01",statements[0],"CREATE"),
            ("2026-03-01",statements[1],second),
        ]:
            result = client.post("/api/ingest", json={"text":subject+" "+statement,"effective_from":day,
                "source":{"kind":"log","title":"Synthetic deployment log"},"reliability":.9})
            assert result.status_code == 200, result.text
            fact, = [f for f in result.json()["extracted_facts"] if f["attribute"] == attribute]
            assert fact["resolution_action"] == action
            target_ids.append(fact["memory_id"])
    with TestClient(create_app(settings)) as client:
        versions = [r for r in client.get("/api/memories").json() if r["attribute"] == attribute]
        old,new = sorted(versions,key=lambda r:r["valid_from"])
        assert [old["id"], new["id"]] == target_ids
        if second != "REPLACE":
            assert old["status"]=="ACTIVE"
            assert new["status"]==("ACTIVE" if second=="COEXIST" else "DISPUTED")
            return
        assert old["status"]=="SUPERSEDED" and new["status"]=="ACTIVE"
        assert old["valid_until"]==new["valid_from"]=="2026-03-01T00:00:00Z"
        edge,=client.get("/api/memories/"+new["id"]+"/relationships").json()
        assert edge["kind"]=="SUPERSEDES" and edge["to_memory_id"]==old["id"]
        assert {e["action"] for e in client.get("/api/resolutions").json()
                if e["memory_id"] in target_ids} == {"CREATE", "REPLACE"}
