"""Preview legacy transition repairs. Opens SQLite read-only and never applies a proposal."""
import argparse
import json
import sqlite3
from pathlib import Path

from .schemas.ingestion import Claim
from .services.normalization import context_key
from .services.transitions import meaning, property_key, transition_parts


def preview(db, subject):
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    rows = list(db.execute("""
        SELECT m.id,n.name,m.attribute,m.value,m.context,m.valid_from,m.valid_until,m.status,
               e.claim,e.submission_id,s.source_id,s.reliability
        FROM memories m JOIN entities n ON n.id=m.entity_id
        JOIN memory_evidence e ON e.memory_id=m.id
        JOIN ingestion_submissions s ON s.id=e.submission_id
        WHERE n.name = ? COLLATE NOCASE AND m.status IN ('ACTIVE','DISPUTED')
    """,(subject,)))
    proposals = []
    for target in rows:
        claim = Claim.model_validate_json(target["claim"])
        parts = transition_parts(claim)
        if not parts or claim.attribute.startswith(("previous_","prior_","former_","old_")):
            continue
        previous,new,scope = parts
        key,_ = property_key(claim.attribute,claim.value,claim.context,claim.evidence)
        if meaning(key,new) != meaning(key,target["value"]):
            continue
        predecessors = {r["id"] for r in rows if r["status"] == "ACTIVE" and r["submission_id"] != target["submission_id"]
                        and r["source_id"] == target["source_id"]
                        and context_key(r["context"]) == scope
                        and property_key(r["attribute"],r["value"],r["context"])[0] == key
                        and meaning(key,r["value"]) == meaning(key,previous)}
        if not predecessors:
            continue
        extras = sorted({r["id"] for r in rows if r["submission_id"] == target["submission_id"]
                         and r["id"] != target["id"] and meaning(key,r["value"]) == meaning(key,previous)})
        boundaries = [r["valid_from"] for r in rows if r["id"] in predecessors]
        ordered = len(predecessors)==1 and target["valid_from"] and all(d and d < target["valid_from"] for d in boundaries)
        proposals.append(dict(subject=subject,canonical_attribute=key,predecessors=sorted(predecessors),
                              target=target["id"],historical_mentions=extras,effective_from=target["valid_from"],
                              recommendation=("Review supersession at the stored boundary." if ordered else
                                              "Confirm effective dates and predecessor before proposing a boundary."),
                              historical_action="Retain historical mentions as evidence; review active status.",
                              requires_approval=True))
    return proposals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--subject",required=True)
    args=parser.parse_args()
    with sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True) as db:
        print(json.dumps(preview(db,args.subject),indent=2))
