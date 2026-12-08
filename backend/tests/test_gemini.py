import json
from dataclasses import replace

import httpx2
import pytest
from fastapi.testclient import TestClient
from google import genai

from app.main import create_app
from app.services.gemini import GeminiProvider
from app.services.providers import ProviderError

PASSAGE = "Server A uses Python 3.10 in production."
FACT = {"subject": "Server A", "attribute": "python_version", "value": "3.10",
        "context": "production", "evidence": PASSAGE}


def generation(content, finish="STOP"):
    return {"candidates": [{"finishReason": finish, "content": {"parts": [{"text": content}]}}]}


@pytest.fixture
def sdk_transport(monkeypatch):
    # The real SDK builds/validates/serializes requests. Only the network is replaced.
    real_client = genai.Client
    clients = []
    def install(handler):
        def factory(*, enterprise, api_key, http_options):
            assert enterprise is False and api_key == "test-key"
            assert http_options.retry_options.attempts == 1
            transport = httpx2.Client(transport=httpx2.MockTransport(handler))
            clients.append(transport)
            http_options.httpx_client = transport
            return real_client(enterprise=False, api_key=api_key, http_options=http_options)
        monkeypatch.setattr(genai, "Client", factory)
    yield install
    for client in clients:
        client.close()


def test_sdk_workflow_and_quota_savings(settings, sdk_transport):
    counts = {"chat": 0, "embeddings": 0}
    def handler(req):
        assert req.url.host == "generativelanguage.googleapis.com"
        assert req.headers["x-goog-api-key"] == "test-key"
        body = json.loads(req.content)
        if req.url.path.endswith(":generateContent"):
            counts["chat"] += 1
            assert "gemini-3.1-flash-lite" in req.url.path
            assert body["generationConfig"]["responseMimeType"] == "application/json"
            assert "facts" in body["generationConfig"]["responseJsonSchema"]["properties"]
            schema = json.dumps(body["generationConfig"]["responseJsonSchema"])
            assert '"maxItems"' not in schema and '"format"' not in schema
            passage = json.loads(body["contents"][0]["parts"][0]["text"])["document"]
            assert passage == PASSAGE + " Server B uses SQLite."
            second = {"subject":"Server B","attribute":"database","value":"SQLite","evidence":"Server B uses SQLite."}
            return httpx2.Response(200, json=generation(json.dumps({"facts":[FACT, second]})))
        assert req.url.path.endswith("gemini-embedding-001:batchEmbedContents")
        counts["embeddings"] += 1
        assert all(r["outputDimensionality"] == 128 for r in body["requests"])
        return httpx2.Response(200, json={"embeddings":[{"values":[1.0]*128} for _ in body["requests"]]})
    sdk_transport(handler)
    config = replace(settings, ai_mode="gemini", api_key="test-key", embedding_dimensions=128)
    with TestClient(create_app(config)) as client:
        payload = {"text":PASSAGE + " Server B uses SQLite.", "source":{"kind":"Note", "title":"One"}}
        receipt = client.post("/api/ingest", json=payload).json()
        assert receipt["provider_mode"] == "gemini" and len(receipt["created_memories"]) == 2
        assert client.post("/api/ingest", json=payload).json()["replayed"]
        payload["source"]["title"] = "Two"
        assert len(client.post("/api/ingest", json=payload).json()["duplicate_memories"]) == 2
        assert counts == {"chat":1, "embeddings":1}
    # Fresh provider and RAM cache: exact matches still need zero embedding calls.
    with TestClient(create_app(config)) as client:
        payload["source"]["title"] = "Three"
        assert len(client.post("/api/ingest", json=payload).json()["duplicate_memories"]) == 2
        assert counts == {"chat":2, "embeddings":1}
        # Different validity creates new memories, but their embedding inputs are unchanged.
        dated = client.post("/api/ingest", json={**payload, "effective_from":"2026-01-01"}).json()
        assert len(dated["created_memories"]) == 2
        query = {"query":"server a python version 3.10 production", "subject":"Server A"}
        assert len(client.post("/api/memories/search", json=query).json()["results"]) == 2
        assert counts == {"chat":2, "embeddings":1}
        for _ in range(2):
            hits = client.post("/api/memories/search",json={"query":"version","subject":"Server A"}).json()
            assert len(hits["results"]) == 2
        assert counts == {"chat":2, "embeddings":2}


@pytest.mark.parametrize("first_day,second_day", [(None, "2026-01-01"), ("2026-01-01", None)])
def test_dated_observation_reuses_gemini_extraction_after_restart(settings, sdk_transport, first_day, second_day):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith(":generateContent"):
            return httpx2.Response(200, json=generation(json.dumps({"facts": [FACT]})))
        return httpx2.Response(200, json={"embeddings": [{"values": [1.0] * 128}]})

    sdk_transport(handler)
    config = replace(settings, ai_mode="gemini", api_key="test-key", embedding_dimensions=128)
    payload = {"text": PASSAGE, "source": {"kind": "log", "title": "Synthetic deployment"}}
    with TestClient(create_app(config)) as client:
        first = client.post("/api/ingest", json={**payload, "effective_from": first_day}).json()
    with TestClient(create_app(config)) as client:
        second = client.post("/api/ingest", json={**payload, "effective_from": second_day}).json()
        assert first["submission_id"] != second["submission_id"]
        old, = first["extracted_facts"]
        new, = second["extracted_facts"]
        assert old["memory_id"] == new["memory_id"] and new["policy"] == "phase3.same_observation"
        assert client.get("/api/memories/" + old["memory_id"]).json()["valid_from"] == "2026-01-01T00:00:00Z"
        assert len(calls) == 2  # One generation and one embedding across both processes.


@pytest.mark.parametrize("failure,status,calls", [
    ("timeout",504,3), ("auth",502,1), ("quota",429,1), ("service",503,3),
    ("invalid_json",502,1), ("missing_fields",502,1), ("incomplete",502,1),
    ("invalid_vector",502,2),
])
def test_sdk_errors_rollback(settings, sdk_transport, monkeypatch, failure, status, calls):
    seen = []
    def handler(req):
        seen.append(req.url.path)
        if failure == "timeout":
            raise httpx2.ReadTimeout("sensitive detail")
        codes = {"auth":403, "quota":429, "service":503}
        if failure in codes:
            code = codes[failure]
            return httpx2.Response(code,json={"error":{"message":"sensitive detail","code":code}})
        if "batchEmbedContents" in req.url.path:
            return httpx2.Response(200,json={"embeddings":[{"values":[1.0]}]})
        content = {"invalid_json":"sensitive detail", "missing_fields":'{"facts":[{}]}'}.get(
            failure, json.dumps({"facts":[FACT]}))
        return httpx2.Response(200,json=generation(content, "MAX_TOKENS" if failure=="incomplete" else "STOP"))
    sdk_transport(handler)
    monkeypatch.setattr("app.services.gemini.time.sleep", lambda _: None)
    with TestClient(create_app(replace(settings, ai_mode="gemini", api_key="test-key"))) as client:
        response = client.post("/api/ingest",json={"text":PASSAGE,"source":{"title":"Demo","kind":"Note"}})
        assert response.status_code == status and len(seen) == calls
        assert "sensitive detail" not in response.text
        assert client.get("/api/ingestion/history").json() == client.get("/api/sources").json() == []


def test_transient_retry_and_classification(settings, sdk_transport, monkeypatch):
    attempts = []
    def handler(req):
        attempts.append(req.url.path)
        if len(attempts) == 1:
            return httpx2.Response(503,json={"error":{"code":503,"message":"busy"}})
        body = json.loads(req.content)
        fields = json.loads(body["contents"][0]["parts"][0]["text"])
        assert fields["attribute"] == "purpose"
        return httpx2.Response(200,json=generation('{"meaning":"equivalent","explanation":"Paraphrased purpose","incoming_quote":"document changes","existing_quote":"record changes"}'))
    sdk_transport(handler)
    monkeypatch.setattr("app.services.gemini.time.sleep", lambda _: None)
    provider = GeminiProvider(replace(settings, ai_mode="gemini", api_key="test-key"))
    assert provider.equivalent("purpose","document changes","record changes")
    assert len(attempts) == 2 and len(set(attempts)) == 1


def test_no_paid_or_mock_fallback(settings):
    with pytest.raises(ValueError):
        replace(settings, ai_mode="gemini", chat_model="paid-only-model")
    provider = GeminiProvider(replace(settings, ai_mode="gemini", api_key=""))
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        provider.extract(PASSAGE)


def test_descriptive_classifier_reached_only_at_matching_scope(client, monkeypatch):
    provider = client.app.state.providers.extraction
    comparisons = []
    def equivalent(attr, new, old):
        comparisons.append((attr, new, old))
        return True
    monkeypatch.setattr(provider, "equivalent", equivalent)
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0]*128 for _ in texts])
    def submit(value, date=None):
        return client.post("/api/ingest", json={"text":f"Atlas's purpose is {value}.",
            "source":{"title":"Notes","kind":"Note"}, "effective_from":date}).json()
    first = submit("record changes")
    assert submit("document changes")["duplicate_memories"] == first["created_memories"]
    assert submit("document revisions", "2026-01-01")["potential_conflicts"]
    assert comparisons == [("purpose", "document changes", "record changes")]
