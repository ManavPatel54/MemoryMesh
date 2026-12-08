"""Create and serve a new temporary mock workspace, or just verify it."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi.testclient import TestClient

from app.main import create_app
from .run import DATA, payload, settings


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true",help="Verify the seed and exit.")
    args=parser.parse_args()
    records={r["id"]:r for r in DATA}
    order=["cedar1","cedar2","dep1","cedar3","cedar4","cedar5","cedar6"]
    with TemporaryDirectory(prefix="memorymesh-demo-") as tmp:
        config=settings(Path(tmp)/"demo.sqlite")
        with TestClient(create_app(config)) as api:
            ids={}
            for key in order:
                row=records[key]
                response=api.post("/api/ingest",json=payload(row))
                response.raise_for_status()
                fact,=response.json()["extracted_facts"]
                assert fact["resolution_action"]==row["action"]
                ids[key]=fact["memory_id"]
            assert ids["cedar1"]==ids["cedar2"]
            def get(path):
                response=api.get("/api/"+path)
                response.raise_for_status()
                return response.json()
            assert ids["dep1"] in get("memories/"+ids["cedar4"]+"/impact")["potentially_affected_ids"]
            assert {"SUPERSEDES","CONTRADICTS","DEPENDS_ON","SUPPORTED_BY"} <= {e["kind"] for e in get("graph?mode=history")["edges"]}
            for key in ["cedar3","cedar5","cedar6"]:
                row=records[key]
                response=api.post("/api/query",json={"question":row["question"]})
                response.raise_for_status()
                answer=response.json()
                assert {m["value"] for m in answer["evidence"]}==set(row["expected_values"])
                assert all(m["sources"] and m["evidence"] for m in answer["evidence"])
                assert bool(answer["warnings"])==(key=="cedar6")
            print("Verified seven submissions, duplicate identity, history, context, dispute, citations and dependency impact.")
        if not args.verify:
            uvicorn.run(create_app(config),host="127.0.0.1",port=8101)


if __name__=="__main__":
    main()
