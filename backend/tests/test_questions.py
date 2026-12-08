import pytest
from app.services.providers import ProviderError


def ingest(c, text, day=None):
    r=c.post("/api/ingest",json=dict(text=text,effective_from=day,source=dict(title="Synthetic register",kind="log"),reliability=.95))
    r.raise_for_status()
    return r.json()["extracted_facts"][0]["memory_id"]


def ask(c, question="Database", **filters):
    r=c.post("/api/query",json=dict(question=question,**filters))
    r.raise_for_status()
    return r.json()


def test_timeline_and_scope(client):
    a=ingest(client,"Server A uses SQLite in production.","2025-01-01")
    b=ingest(client,"Server A migrated to MySQL in production.","2025-03-01")
    c=ingest(client,"Server A migrated to PostgreSQL in production.","2025-05-01")
    ingest(client,"Server A uses SQLite in testing.","2025-01-01")
    scope=dict(subject="Server A",context="production")
    for day,ids in [("2024-12-31",[]),("2025-02-28",[a]),("2025-03-01",[b]),("2025-05-01",[c]),(None,[c])]:
        assert ask(client,as_of=day,**scope)["memory_ids"]==ids
    history=ask(client,"Database history",**scope)
    assert history["memory_ids"]==[a,b,c]
    assert sum(e["kind"]=="SUPERSEDES" for e in history["relationships"])==2
    assert all(e["sources"] and e["evidence"] for e in history["evidence"])


def test_unknown_and_dispute(client):
    a=ingest(client,"Atlas uses SQLite.")
    b=ingest(client,"Atlas uses MySQL.")
    assert not ask(client,subject="Atlas",as_of="2025-01-01")["memory_ids"]
    result=ask(client,subject="Atlas")
    assert set(result["memory_ids"])=={a,b} and result["warnings"]
    assert not ask(client,subject="Absent")["evidence"]


def test_dependent_cycle(client):
    a=ingest(client,"Payment Service depends on Authentication Service.")
    b=ingest(client,"Authentication Service depends on Payment Service.")
    for source,target in [(a,b),(a,b),(b,a)]:
        assert client.post(f"/api/memories/{source}/dependencies",json={"target_id":target}).status_code==200
    assert client.get(f"/api/memories/{a}/impact").json()["potentially_affected_ids"]==[b]
    assert client.post(f"/api/memories/{a}/dependencies",json={"target_id":a}).status_code==422


@pytest.mark.parametrize("status",[429,503,504,502])
def test_keyword_fallback(client,monkeypatch,status):
    a=ingest(client,"Server A uses SQLite.")
    def fail(_):
        raise ProviderError("synthetic failure",status)
    monkeypatch.setattr(client.app.state.providers.embeddings,"embed",fail)
    result=ask(client,"SQLite")
    assert result["retrieval_mode"]=="keyword" and result["memory_ids"]==[a]
    assert result["provider_status"]==f"embedding_error_{status}"

def test_legacy_equivalent_predecessors(client,monkeypatch):
    obs="Server A uses Python 3.10 in production."
    a=ingest(client,obs)
    with monkeypatch.context() as patch:
        patch.setattr("app.services.ingestion.same_observation",lambda *args:None)
        b=ingest(client,obs,"2025-01-01")
    c=ingest(client,"Server A upgraded from Python 3.10 to Python 3.12 in production.","2025-05-01")
    assert ask(client,"Python",subject="Server A",as_of="2025-04-30")["memory_ids"]==[b]
    assert ask(client,"Python",subject="Server A",as_of="2025-05-01")["memory_ids"]==[c]
    history=ask(client,"Python history",subject="Server A")
    assert {e["to_id"] for e in history["relationships"] if e["kind"]=="SUPERSEDES"}=={a,b}


def test_invalid_cloud_citation_is_excluded(client,monkeypatch):
    from dataclasses import replace
    from uuid import uuid4
    from app.services.questions import Selection
    known=ingest(client,"Atlas uses SQLite.")
    fake=uuid4()
    state=client.app.state
    monkeypatch.setattr(state,"settings",replace(state.settings,ai_mode="gemini"))
    monkeypatch.setattr(state.providers.extraction,"_structured",lambda *args:Selection(memory_ids=[fake]),raising=False)
    r=ask(client,"SQLite")
    assert r["memory_ids"]==[known] and r["provider_status"]=="selection_error_502"
    assert str(fake) not in str(r)
