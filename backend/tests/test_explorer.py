from .test_questions import ingest


def test_empty_explorer(client):
    assert not client.get("/api/graph").json()["nodes"]
    stats=client.get("/api/analytics").json()
    assert stats["total"]==stats["entities"]==stats["open"]==stats["resolved"]==0
    assert stats["activity"]==[] and stats["confidence"] is None
    assert client.get("/api/graph?mode=historical").status_code==422


def test_graph_versions_provenance_and_limits(client):
    old=ingest(client,"Server A uses SQLite in production.","2025-01-01")
    dep=ingest(client,"Payment Service depends on Server A.","2025-02-01")
    new=ingest(client,"Server A migrated to MySQL in production.","2025-03-01")
    def get(query):
        r=client.get("/api/graph?"+query)
        r.raise_for_status()
        obj=r.json()
        nodes={v["id"] for v in obj["nodes"]}
        assert len(nodes)==len(obj["nodes"])
        assert all(e["source"] in nodes and e["target"] in nodes for e in obj["edges"])
        return obj
    graph=get("mode=history")
    links={(e["source"],e["kind"],e["target"]) for e in graph["edges"]}
    assert ("memory:"+new,"SUPERSEDES","memory:"+old) in links
    assert ("memory:"+dep,"DEPENDS_ON","memory:"+old) in links
    assert {"HAS_MEMORY","SUPPORTED_BY"} <= {e["kind"] for e in graph["edges"]}
    for day,expected in [("2025-02-28",old),("2025-03-01",new)]:
        g=get("entity=Server%20A&mode=historical&as_of="+day)
        assert [v["record"]["id"] for v in g["nodes"] if v["kind"]=="memory"]==[expected]
    assert get("mode=history&limit=1")["truncated"]
    d=client.get("/api/graph/memories/"+new).json()
    assert d["evidence"] and len(d["history"])==2 and d["impact"][0]["id"]==dep


def test_conflict_analytics(client):
    a=ingest(client,"Cedar uses SQLite.")
    b=ingest(client,"Cedar uses MySQL.")
    graph=client.get("/api/graph").json()
    assert any(e["source"]=="memory:"+b and e["target"]=="memory:"+a and e["kind"]=="CONTRADICTS" for e in graph["edges"])
    s=client.get("/api/analytics").json()
    assert (s["total"],s["open"],s["entities"],s["sources"])==(2,1,1,1)
    conflict,=client.get("/api/conflicts").json()
    client.post("/api/conflicts/"+conflict["id"]+"/resolve",json={"action":"COEXIST","rationale":"Synthetic review."}).raise_for_status()
    s=client.get("/api/analytics").json()
    assert s["resolved"]==1 and s["open"]==0 and s["statuses"]["ACTIVE"]==2
    assert client.get("/api/graph/memories/"+b).json()["conflicts"][0]["decision"]["action"]=="COEXIST"
