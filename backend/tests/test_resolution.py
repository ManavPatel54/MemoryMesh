def ingest(client, passage, title="Deployment log"):
    response = client.post("/api/ingest", json={"text": passage, "source":{"title":title,"kind":"log"}, "reliability":0.95})
    assert response.status_code == 200, response.text
    receipt = response.json()
    return receipt["extracted_facts"][0], receipt


def test_versions_and_late_arrival(client):
    old, _ = ingest(client, "Server A uses Python 3.10 in production from 2025-01-01.")
    new, _ = ingest(client, "Server A upgraded to Python 3.12 in production from 2025-03-01.")
    assert new["resolution_action"] == "REPLACE"
    late, _ = ingest(client, "Server A uses Python 3.10 in production from 2025-02-01.")
    assert late["resolution_action"] == "COEXIST"
    versions = client.get(f"/api/memories/{new['memory_id']}/history").json()
    assert [v["status"] for v in versions] == ["SUPERSEDED","ACTIVE"]
    assert versions[0]["id"] == old["memory_id"] and versions[0]["valid_until"] == versions[1]["valid_from"]


def test_review_replay(client):
    ingest(client,"Server A uses SQLite in production.")
    _, receipt = ingest(client,"Server A uses MySQL.")
    url = "/api/conflicts/" + receipt["potential_conflicts"][0]
    assert not client.get(url).json()["resolved"]
    review = {"action":"COEXIST","rationale":"Reviewed environment-specific deployment records."}
    assert client.post(url+"/resolve",json={"action":"REPLACE","rationale":"Reviewed records."}).status_code == 409
    first = client.post(url+"/resolve",json=review)
    assert first.status_code == 200 and client.post(url+"/resolve",json=review).json() == first.json()
    assert client.get(url).json()["resolved"]
    assert len(client.get("/api/resolutions").json()) == 3


def test_port_and_tags(client):
    bad,_ = ingest(client,"Atlas's tcp port is 90000.")
    assert bad["resolution_action"] == "REJECT"
    ingest(client,"Atlas's tag is blue.")
    second,_ = ingest(client,"Atlas's tag is green.")
    assert second["resolution_action"] == "COEXIST"


def test_partial_configuration(client):
    ingest(client, """Atlas's configuration is {"port":80,"threads":4} in production from 2025-01-01.""")
    fact,_ = ingest(client, """Atlas's configuration was patched to {"port":81} in production from 2025-03-01.""")
    assert fact["resolution_action"] == "MODIFY"
    import json
    memory = client.get("/api/memories/"+fact["memory_id"]).json()
    assert json.loads(memory["value"]) == {"port":81,"threads":4}
