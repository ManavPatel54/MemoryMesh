import pytest


def submit(client, text, source="runtime log", reliability=.5):
    response = client.post("/api/ingest", json={"text": text, "source":{"title":source, "kind":"log"},
                                                "reliability":reliability})
    assert response.status_code == 200, response.text
    return response.json()["extracted_facts"][0]


@pytest.mark.parametrize("subject,old_value,new_value,old_scope,new_scope", [
    ("Server Gamma", "3.10", "Python 3.12", "production", "in production"),
    ("Canary Node", "Python 3.10", "3.12", "in production", "production"),
])
def test_grounded_migration_receipts(client, monkeypatch, subject, old_value, new_value, old_scope, new_scope):
    provider = client.app.state.providers.extraction
    extract = provider.extract

    def variations(text):
        result, warnings = extract(text)
        first = " uses " in text
        result.facts[0] = result.facts[0].model_copy(update={
            "value": old_value if first else new_value, "context": old_scope if first else new_scope})
        return result, warnings

    monkeypatch.setattr(provider, "extract", variations)
    old = submit(client, f"{subject} uses Python 3.10 in production, effective January 1, 2026.")
    new = submit(client, f"{subject} migrated from Python 3.10 to Python 3.12 in production, effective March 1, 2026.")
    assert old["confidence"] == new["confidence"] == .575
    assert new["resolution_action"] == "REPLACE"
    history = client.get("/api/memories/"+new["memory_id"]+"/history").json()
    assert [r["status"] for r in history] == ["SUPERSEDED", "ACTIVE"]
    assert history[0]["valid_until"] == history[1]["valid_from"] == "2026-03-01T00:00:00Z"
    edge, = client.get("/api/memories/"+new["memory_id"]+"/relationships").json()
    assert edge == {"kind":"SUPERSEDES","from_memory_id":new["memory_id"],"to_memory_id":old["memory_id"]}
    event = next(e for e in client.get("/api/resolutions").json() if e["action"] == "REPLACE")
    assert event["existing_ids"] == [old["memory_id"]]
    assert event["resulting"][old["memory_id"]] == "SUPERSEDED"


@pytest.mark.parametrize("previous,scope,source,reliability,expected", [
    ("3.9","production","runtime log",.5,"DISPUTED"),
    ("3.10","staging","runtime log",.5,"COEXIST"),
    ("3.10","production","other source",.5,"DISPUTED"),
    ("3.10","production","runtime log",.2,"DISPUTED"),
])
def test_transition_guards(client, previous, scope, source, reliability, expected):
    old = submit(client,"Atlas uses Python 3.10 in production, effective January 1, 2026.")
    new = submit(client,f"Atlas migrated from Python {previous} to Python 3.12 in {scope}, effective March 1, 2026.",
                 source,reliability)
    assert new["resolution_action"] == expected
    assert client.get("/api/memories/"+old["memory_id"]).json()["status"] == "ACTIVE"
