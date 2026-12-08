import pytest
from app.schemas.ingestion import Claim, Extraction


@pytest.mark.parametrize("subject,attribute,previous,target,verb,new_attribute,scope", [
    ("Server Omega","python_version","Python 3.10","Python 3.12","officially migrated","software_version","production"),
    ("Finch","production_language","Python 3.10","Python 3.12","officially migrated","python_version","production"),
    ("Billing Node","java_version","Java 17","Java 21","upgraded","production_software_version","production"),
    ("Orders Node","postgresql_version","PostgreSQL 14","PostgreSQL 16","migrated","database_version","testing"),
    ("Morgan","job_title","Developer","Team Lead","was promoted","position",None),
    ("East Office","office_closing_time","5 PM","6 PM","closing time changed","closing_hour",None),
    ("Cedar Company","leave_policy","20","25 days","leave policy changed","leave_entitlement",None),
])
def test_split_cloud_transition(client,monkeypatch,subject,attribute,previous,target,verb,new_attribute,scope):
    name = " in "+scope if scope else ""
    initial = f"{subject} uses {previous}{name}."
    update = f"{subject} {verb} from {previous} to {target}{name}."
    def extract(passage):
        base = dict(subject=subject,evidence=passage,context=scope)
        if passage==initial:
            val = previous.split()[-1] if attribute.endswith("_version") else previous
            return Extraction(facts=[Claim(**base,attribute=attribute,value=val)]),[]
        return Extraction(facts=[
            Claim(**base,attribute="previous_"+new_attribute,value=previous),
            Claim(**base,attribute=new_attribute,value=target)]),[]
    monkeypatch.setattr(client.app.state.providers.extraction,"extract",extract)
    def submit(passage,date):
        r=client.post("/api/ingest",json=dict(text=passage,effective_from=date,reliability=.9,
                                             source=dict(title="Synthetic record",kind="log")))
        assert r.status_code==200,r.text
        return r.json()
    submit(initial,"2026-01-01")
    receipt=submit(update,"2026-03-01")
    decision,=receipt["extracted_facts"]
    assert decision["resolution_action"]=="REPLACE"
    assert decision["previous_value"]==previous
    assert submit(update,"2026-03-01")["replayed"]
    rows=client.get("/api/memories").json()
    assert len(rows)==2
    old,new=sorted(rows,key=lambda r:r["valid_from"])
    assert old["status"]=="SUPERSEDED" and new["status"]=="ACTIVE"
    assert old["valid_until"]==new["valid_from"]=="2026-03-01T00:00:00Z"
    edge,=client.get("/api/memories/"+new["id"]+"/relationships").json()
    assert edge["kind"]=="SUPERSEDES" and edge["to_memory_id"]==old["id"]
    assert [r["action"] for r in client.get("/api/resolutions").json()].count("REPLACE")==1


def test_product_namespace():
    from app.services.transitions import property_key
    assert property_key("software_version","Java 17","production")[0]=="java_version"
    assert property_key("software_version","Python 17","production")[0]=="python_version"
    assert property_key("software_version","17","production")[0]=="software_version"
    assert property_key("language", "Python")[0] == "language"
    assert property_key("runtime", "17")[0] == "runtime"
    assert property_key("runtime_java_version", "Python 17")[0] == "runtime_java_version"


@pytest.mark.parametrize("shorten_first,short_name", [(False, "Finch 1a2b3c4d"), (True, "Server Finch")])
def test_actor_grounded_in_direct_excerpts(client, monkeypatch, shorten_first, short_name):
    def extract(passage):
        first = "uses" in passage
        subject = short_name if first == shorten_first else "Server Finch 1a2b3c4d"
        return Extraction(facts=[Claim(subject=subject, attribute="java_version", context="production",
                                       value="17" if first else "Java 21", evidence=passage)]), []

    monkeypatch.setattr(client.app.state.providers.extraction, "extract", extract)
    for day, clause, action in [("2026-01-01", "uses Java 17", "CREATE"),
                                ("2026-03-01", "upgraded from Java 17 to Java 21", "REPLACE")]:
        r = client.post("/api/ingest", json={"source": {"kind": "log", "title": "Synthetic notes"},
                        "text": f"Server Finch 1a2b3c4d {clause} in production.", "effective_from": day})
        r.raise_for_status()
        fact, = r.json()["extracted_facts"]
        assert (fact["subject"], fact["resolution_action"]) == ("Server Finch 1a2b3c4d", action)


def test_live_java_attribute_variation_disputes_plain_observation(client, monkeypatch):
    def extract(passage):
        attribute, value = ("java_version", "17") if "17" in passage else ("runtime_java_version", "Java 21")
        return Extraction(facts=[Claim(subject="Finch", attribute=attribute, value=value,
                                       context="production", evidence=passage)]), []

    monkeypatch.setattr(client.app.state.providers.extraction, "extract", extract)
    for version, day, action in [(17, "2026-01-01", "CREATE"), (21, "2026-03-01", "DISPUTED")]:
        result = client.post("/api/ingest", json={
            "text": f"Finch uses Java {version} in production.", "effective_from": day,
            "source": {"kind": "log", "title": "Synthetic release log"},
        })
        result.raise_for_status()
        assert result.json()["extracted_facts"][0]["resolution_action"] == action


@pytest.mark.parametrize("initial,day,scope,outcome", [
    (False,"2026-03-01","production","CREATE"),
    (True,None,"production","DISPUTED"),
    (True,"2025-12-01","production","DISPUTED"),
    (True,"2026-03-01","testing","COEXIST"),
])
def test_structured_transition_boundaries(client,monkeypatch,initial,day,scope,outcome):
    def extract(text):
        update="migrated" in text
        return Extraction(facts=[Claim(subject="Canary",attribute="software_version",value="Java 21" if update else "Java 17",
             evidence=text,context=scope if update else "production",operation="UPDATE" if update else "ASSERT",
             previous_value="Java 17" if update else None)]),[]
    monkeypatch.setattr(client.app.state.providers.extraction,"extract",extract)
    base=dict(source={"kind":"log","title":"Canary"},reliability=.9)
    if initial:
        client.post("/api/ingest",json=dict(**base,text="Canary uses Java 17 in production.",effective_from="2026-01-01")).raise_for_status()
    result=client.post("/api/ingest",json=dict(**base,text=f"Canary migrated from Java 17 to Java 21 in {scope}.",effective_from=day))
    result.raise_for_status()
    assert result.json()["extracted_facts"][0]["resolution_action"]==outcome
    rows=client.get("/api/memories").json()
    assert len(rows)==1+int(initial)
    if initial:
        assert next(r for r in rows if r["value"]=="Java 17")["status"]=="ACTIVE"


@pytest.mark.parametrize("day,expected",[("2026-03-01","REPLACE"),(None,"DISPUTED")])
def test_employer_scoped_promotion_trace(client,monkeypatch,day,expected):
    def extract(text):
        update="promoted" in text
        return Extraction(facts=[Claim(subject="Rahul",attribute="job_title",context="Acme Technologies",
            value="Team Lead" if update else "Software Developer",previous_value="Software Developer" if update else None,
            operation="UPDATE" if update else "ASSERT", evidence=text)]),[]
    monkeypatch.setattr(client.app.state.providers.extraction,"extract",extract)
    base={"source":{"kind":"log","title":"Staff register"},"reliability":.9}
    old=client.post("/api/ingest",json=dict(**base,text="Rahul works as a Software Developer at Acme Technologies.",effective_from="2026-01-01")).json()["extracted_facts"][0]
    body=dict(**base,text="Rahul was officially promoted from Software Developer to Team Lead at Acme Technologies.",effective_from=day)
    result=client.post("/api/ingest",json=body).json()["extracted_facts"][0]
    assert old["confidence"]==result["confidence"]==.735
    assert result["resolution_action"]==expected
    assert result["policy"]=="phase3.explicit_transition"
    assert result["checks"]["previous_and_target_match"]
    assert result["checks"]["later_effective_start"]==bool(day)
    assert client.post("/api/ingest",json=body).json()["replayed"]
    assert client.get("/api/resolutions").json()[0]["checks"]==result["checks"]


def test_competing_assertions_and_multiple_predecessors(client):
    def submit(text,day,reliability):
        response=client.post("/api/ingest",json={"text":text,"effective_from":day,"reliability":reliability,
            "source":{"kind":"log","title":"Register"}})
        response.raise_for_status()
        return response.json()["extracted_facts"][0]
    first=submit("Server A uses Python 3.10 in production.","2026-01-01",.9)
    second=submit("Server A uses Python 3.11 in production.","2026-02-01",.9)
    assert second["confidence"]==first["confidence"] and second["resolution_action"]=="DISPUTED"
    update=submit("Server A upgraded from Python 3.10 to Python 3.12 in production.","2026-03-01",.2)
    assert update["confidence"]<first["confidence"] and update["resolution_action"]=="DISPUTED"
    assert not update["checks"]["unique_conflicting_candidate"]


def test_dated_resubmission_then_transition(client):
    def submit(text,day):
        response=client.post("/api/ingest",json={"text":text,"effective_from":day,"reliability":.9,
            "source":{"title":"Release notes","kind":"log"}})
        response.raise_for_status()
        return response.json()["extracted_facts"][0]
    original="Server Finch uses Python 3.10 in production."
    initial=submit(original,None)
    enriched=submit(original,"2026-01-01")
    assert enriched["memory_id"]==initial["memory_id"] and enriched["policy"]=="phase3.same_observation"
    assert submit(original,None)==initial
    assert len(client.get("/api/memories/"+initial["memory_id"]+"/sources").json()["evidence"])==2
    new=submit("Server Finch upgraded from Python 3.10 to Python 3.12 in production.","2026-03-01")
    assert new["resolution_action"]=="REPLACE"
    rows=client.get("/api/memories").json()
    old=[m for m in rows if m["id"]!=new["memory_id"]]
    assert len(old)==1 and all(m["status"]=="SUPERSEDED" and m["valid_until"]=="2026-03-01T00:00:00Z" for m in old)
    assert old[0]["valid_from"]=="2026-01-01T00:00:00Z"
    assert len(client.get("/api/memories/"+new["memory_id"]+"/relationships").json())==1


@pytest.mark.parametrize("first_day,next_day,passage,source,shared", [
    ("2026-01-01",None,"Atlas uses SQLite.","Notes",True),
    ("2026-01-01","2026-02-01","Atlas uses SQLite.","Notes",False),
    (None,"2026-02-01","Atlas runs SQLite.","Notes",False),
    (None,"2026-02-01","Atlas uses SQLite.","Other notes",False),
])
def test_observation_identity(client,first_day,next_day,passage,source,shared):
    def post(body,day,title):
        response=client.post("/api/ingest",json={"text":body,"effective_from":day,
                             "source":{"kind":"note","title":title}})
        response.raise_for_status()
        return response.json()["extracted_facts"][0]["memory_id"]
    first=post("Atlas uses SQLite.",first_day,"Notes")
    second=post(passage,next_day,source)
    assert (first==second)==shared
    if shared:
        assert client.get("/api/memories/"+first).json()["valid_from"].startswith(first_day)
