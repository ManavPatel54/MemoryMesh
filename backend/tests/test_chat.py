import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.services.providers import ProviderError


def send(c,text,id=None):
    response=c.post("/api/chat",json={"conversation_id":id,"message":text})
    response.raise_for_status()
    return response.json()


@pytest.mark.parametrize("text",["Hi!","What does Atlas use?","If Atlas uses SQLite, what changes?",
                                 "Maybe Atlas uses SQLite.","The assistant said Atlas uses SQLite."])
def test_not_durable(client,text):
    r=send(client,text)
    assert not r["assistant"]["actions"]
    assert not client.get("/api/memories").json()


def test_history_persistence_and_cross_chat(settings):
    with TestClient(create_app(settings)) as c:
        old="Server A uses Python 3.10 in production from 2025-01-01."
        r=send(c,old)
        thread=r["conversation_id"]
        assert send(c,old,thread)["assistant"]["actions"][0]["replayed"]
        updated=send(c,"Server A upgraded from Python 3.10 to Python 3.12 in production from 2025-03-01.",thread)
        assert updated["assistant"]["actions"][0]["action"]=="REPLACE"
        previous=send(c,"What was the previous version?",thread)["assistant"]
        assert [f["value"] for f in previous["evidence"]]==["3.10"]
        assert previous["evidence"][0]["evidence"][0]["excerpt"]==old
        assert previous["evidence"][0]["sources"][0]["kind"]=="Chat message"
        assert send(c,"Server A uses Python 3.13 in production.",thread)["assistant"]["actions"][0]["action"]=="DISPUTED"
    with TestClient(create_app(settings)) as c:
        assert len(c.get("/api/conversations/"+thread).json()["messages"])==10
        answer=send(c,"Which Python version did Server A use in production in February 2025?")
        assert answer["conversation_id"]!=thread
        assert [f["value"] for f in answer["assistant"]["evidence"]]==["3.10"]


def test_mixed_and_credentials(client):
    r=send(client,"Atlas uses SQLite in production. Which database does it use in production?")
    assert r["assistant"]["actions"][0]["action"]=="CREATE"
    assert r["assistant"]["evidence"][0]["value"]=="SQLite"
    assert client.post("/api/chat",json={"message":"my password is synthetic"}).status_code==422
    assert len(client.get("/api/conversations/"+r["conversation_id"]).json()["messages"])==2


def test_quota(client,monkeypatch):
    def fail(*args):
        raise ProviderError("Quota exhausted",429)
    monkeypatch.setattr(client.app.state.providers.extraction,"extract",fail)
    msg=send(client,"Atlas uses MySQL.")["assistant"]
    assert "429" in msg["content"] and not msg["actions"] and not client.get("/api/memories").json()

def test_upgrade_populated_v4_preserves_memory(settings):
    from app.database import open_database
    from app.migrations import migrate
    with TestClient(create_app(settings)) as api:
        key=send(api,"Cedar uses MySQL.")["assistant"]["actions"][0]["memory_id"]
    engine=open_database(settings.database_url)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE chat_messages")
        conn.exec_driver_sql("DROP TABLE conversations")
        conn.exec_driver_sql("PRAGMA user_version=4")
    migrate(engine)
    engine.dispose()
    with TestClient(create_app(settings)) as api:
        assert api.get("/api/memories/"+key).json()["value"]=="MySQL"
        assert api.get("/api/conversations").json()==[]
        assert send(api,"Which database does Cedar use?")["assistant"]["evidence"][0]["id"]==key

def test_hosted_multifact_request_and_grounded_response(client,monkeypatch):
    from dataclasses import replace
    from app.services.chat import ChatAnswer,TurnPlan
    state=client.app.state
    monkeypatch.setattr(state,"settings",replace(state.settings,ai_mode="gemini"))
    provider=state.providers.extraction
    texts=["Atlas uses SQLite.","Birch uses MySQL.","Draft a comparison."]
    generated="Atlas uses SQLite while Birch uses MySQL. Consider testing backups."
    seen=[]
    def structured(instruction,payload,contract):
        seen.append((contract,payload))
        if contract is TurnPlan:
            if payload["current_user_message"]=="Shorten that.":
                assert any(m["content"]==generated for m in payload["recent_dialogue"])
                return contract(segments=[{"intent":"general","passage":"Shorten that."}],retrieval_question="Compare database for Atlas and Birch")
            return contract(segments=[dict(intent=k,passage=t) for k,t in zip(["fact","fact","current question"],texts)],
                            retrieval_question="Compare database for Atlas and Birch")
        assert contract is ChatAnswer
        assert {f["value"] for f in payload["evidence"]}=={"SQLite","MySQL"}
        return contract(response=generated)
    monkeypatch.setattr(provider,"_structured",structured,raising=False)
    r=send(client," ".join(texts))
    assert r["assistant"]["content"]==generated and len(r["assistant"]["actions"])==2
    assert send(client,"Shorten that.",r["conversation_id"])["assistant"]["actions"]==[]
    assert len(client.get("/api/memories").json())==2


def test_hosted_planner_failure_and_ungrounded_write(client,monkeypatch):
    from dataclasses import replace
    state=client.app.state
    monkeypatch.setattr(state,"settings",replace(state.settings,ai_mode="gemini"))
    def invented(_,payload,contract):
        return contract(segments=[dict(intent="fact",passage="Invented uses SQLite.")],retrieval_question="")
    monkeypatch.setattr(state.providers.extraction,"_structured",invented,raising=False)
    assert "could not ground" in send(client,"Hello!")["assistant"]["content"]
    def fail(*args):
        raise ProviderError("Quota exhausted",429)
    monkeypatch.setattr(state.providers.extraction,"_structured",fail)
    r=send(client,"Atlas uses SQLite.")["assistant"]
    assert "429" in r["content"] and not r["actions"] and not client.get("/api/memories").json()


def test_manage_transcript_preserve_evidence(client):
    thread=client.post("/api/conversations").json()["id"]
    msg=send(client,"Cedar uses MySQL.",thread)["assistant"]
    assert client.patch("/api/conversations/"+thread,json={"title":"Cedar notes"}).json()["title"]=="Cedar notes"
    assert client.delete("/api/conversations/"+thread).status_code==200
    assert client.get("/api/conversations/"+thread).status_code==404
    fact=send(client,"Which database does Cedar use?")["assistant"]["evidence"][0]
    assert fact["id"]==msg["actions"][0]["memory_id"] and fact["evidence"][0]["excerpt"]=="Cedar uses MySQL."

def test_response_failure_preserves_receipt(client,monkeypatch):
    from dataclasses import replace
    from app.services.chat import TurnPlan
    state=client.app.state
    monkeypatch.setattr(state,"settings",replace(state.settings,ai_mode="gemini"))
    def structured(_,payload,contract):
        if contract is TurnPlan:
            return contract(segments=[dict(intent="fact",passage="Atlas uses SQLite.")],retrieval_question="Database for Atlas")
        raise ProviderError("Service unavailable",503)
    monkeypatch.setattr(state.providers.extraction,"_structured",structured,raising=False)
    msg=send(client,"Atlas uses SQLite.")["assistant"]
    assert msg["actions"][0]["action"]=="CREATE" and msg["response_method"]=="local"
    assert "503" in msg["content"] and len(client.get("/api/memories").json())==1
