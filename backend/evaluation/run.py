"""Run from backend with python -m evaluation.run. Uses one fresh mock workspace."""
import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.services import resolution

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
OUTPUT = HERE / "results"


def settings(path):
    return Settings("sqlite:///" + path.as_posix(), ("http://127.0.0.1:5174",), ai_mode="mock")


def payload(row):
    return dict(text=row["text"], effective_from=row["date"], reliability=row["reliability"],
                source=dict(title=row["source"], kind="Synthetic note"))


def words(text):
    return set(re.findall(r"[a-z0-9]+",text.lower())) - set("which what is does did the for in to a on of use uses".split())


def baseline(question, corpus):
    """Top lexical overlap, latest submission wins ties. No oracle filters."""
    candidates=[(len(words(question) & words(row["text"])),i,row) for i,row in enumerate(corpus)]
    score,_,row=max(candidates)
    return [row] if score else []


def evaluate(client):
    results, seen, origins = [], [], {}
    timings=defaultdict(list)
    def call(route, body=None):
        start=perf_counter()
        response=client.get("/api/"+route) if body is None else client.post("/api/"+route,json=body)
        duration=(perf_counter()-start)*1000
        timings[route].append(duration)
        response.raise_for_status()
        return response.json()

    for row in DATA:
        receipt=call("ingest",payload(row))
        facts=receipt["extracted_facts"]
        fact=facts[0] if len(facts)==1 else {}
        seen.append(dict(id=row["id"],text=row["text"],value=fact.get("value","")))
        origins[receipt["submission_id"]]=row
        q=call("query",{"question":row["question"]})
        if row["group"]=="historical":
            timings["historical query"].append(timings["query"][-1])
        if row["action"] in {"REPLACE","MODIFY","DISPUTED","REJECT"}:
            timings["ingest including resolution"].append(timings["ingest"][-1])
        cited=set()
        grounded=True
        for m in q["evidence"]:
            for e in m["evidence"]:
                original=origins.get(e["submission_id"])
                if not original:
                    grounded=False
                    continue
                cited.add(original["id"])
                grounded &= e["excerpt"]==original["text"] and e["reliability"]==original["reliability"] and any(
                    s["id"]==e["source_id"] and s["title"]==original["source"] for s in m["sources"])
        expected=set(row["expected"])
        values=set(row["expected_values"])
        actual={m["value"] for m in q["evidence"]}
        warn=row["group"]=="contradiction"
        citations=(grounded and cited==expected and set(q["memory_ids"])=={m["id"] for m in q["evidence"]})
        answer=actual==values and all(v in q["answer"] for v in values) and bool(q["warnings"])==warn
        if not expected:
            answer &= (q["interpretation"]["Query type"]=="Clarification needed" and "?" in q["answer"]
                       if row["group"]=="clarification" else "enough evidence" in q["answer"])
        base=baseline(row["question"],seen)
        base_values={r["value"] for r in base}
        results.append(dict(id=row["id"],group=row["group"],expected_action=row["action"],action=fact.get("resolution_action"),
            extraction=len(facts)==1 and all(fact.get(k)==row[k] for k in ("subject","attribute","value","context"))
                       and fact.get("evidence")==row["text"] and str(fact.get("valid_from",""))[:10]==row["date"],
            resolution=fact.get("resolution_action")==row["action"],
            detects_conflict=bool(receipt["potential_conflicts"]),expected_conflict=row["action"]=="DISPUTED",
            retrieval=actual==values and cited==expected,qa=answer,citation=citations,
            unsupported=bool(actual-values or cited-expected or not grounded),
            baseline_qa=base_values==values and not warn,baseline_citation={r["id"] for r in base}==expected,
            expected_values=sorted(values),actual_values=sorted(actual),baseline_values=sorted(base_values),
            ingest_ms=round(timings["ingest"][-1],3),query_ms=round(timings["query"][-1],3)))
    count=call("analytics")["total"]
    for index in range(150):
        body=payload(DATA[0])
        body["text"]=f"Archive Node {index} uses SQLite in production."
        start=perf_counter()
        response=client.post("/api/ingest",json=body)
        response.raise_for_status()
        assert len(response.json()["created_memories"])==1
        timings["load ingestion"].append((perf_counter()-start)*1000)
    assert call("analytics")["total"]==count+150
    for _ in range(10):
        call("memories/search",{"query":"production database"})
        call("graph?mode=history")
        call("analytics")
    return results,timings,count


def main():
    decision_times=[]
    decide=resolution.decide
    def measured_decision(*args,**kwargs):
        start=perf_counter()
        result=decide(*args,**kwargs)
        decision_times.append((perf_counter()-start)*1000)
        return result
    with TemporaryDirectory() as tmp, TestClient(create_app(settings(Path(tmp)/"evaluation.db"))) as client:
        with patch.object(resolution,"decide",measured_decision):
            rows,timings,count=evaluate(client)
    timings["decision policy only"]=decision_times
    OUTPUT.mkdir(exist_ok=True)
    metrics={}
    def metric(name,key,subset):
        metrics[name]={"correct":sum(r[key] for r in subset),"n":len(subset)}
    for key in ("extraction","resolution","qa","citation","unsupported","baseline_qa","baseline_citation"):
        metric(key,key,rows)
    for group in ("historical","context","duplicate","contradiction","current"):
        subset=[r for r in rows if r["group"]==group]
        metric(group,"resolution" if group=="duplicate" else "retrieval",subset)
        for key in ("qa","baseline_qa"):
            metric(group+" "+key,key,subset)
    tp=sum(r["detects_conflict"] and r["expected_conflict"] for r in rows)
    fp=sum(r["detects_conflict"] and not r["expected_conflict"] for r in rows)
    fn=sum(not r["detects_conflict"] and r["expected_conflict"] for r in rows)
    confusion=dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn))
    latency={k:dict(n=len(v),median_ms=round(statistics.median(v),2),
                    p95_ms=round(sorted(v)[math.ceil(.95*len(v))-1],2)) for k,v in timings.items()}
    failed=[r["id"] for r in rows if not all(r[k] for k in ("extraction","resolution","qa","citation","retrieval"))
            or r["detects_conflict"]!=r["expected_conflict"] or r["unsupported"]]
    report=dict(mode="mock",scenarios=len(rows),memories=count,metrics=metrics,contradictions=confusion,latency=latency,failed=failed,rows=rows)
    (OUTPUT/"mock.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    with (OUTPUT/"mock.csv").open("w",newline="",encoding="utf-8") as out:
        writer=csv.DictWriter(out,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    summary=["# Deterministic evaluation", "",f"{len(rows)} submissions and questions, {count} stored memories.","","| Measure | Count |","|---|---:|"]
    summary.extend(f"| {k} | {m['correct']}/{m['n']} |" for k,m in metrics.items())
    summary+=["",f"Contradictions: {confusion}","",f"Failed scenarios: {', '.join(failed) or 'none'}","",
              "| Endpoint | Calls | Median ms | p95 ms |","|---|---:|---:|---:|"]
    summary.extend(f"| {k} | {m['n']} | {m['median_ms']} | {m['p95_ms']} |" for k,m in latency.items())
    (OUTPUT/"SUMMARY.md").write_text("\n".join(summary)+"\n",encoding="utf-8")
    print("\n".join(summary))


if __name__=="__main__":
    main()
