from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import or_, select, text

from ..models.records import Conflict, Memory, MemoryRelationship, MemoryStatus
from ..schemas.records import Input, MemoryRead
from ..services.normalization import context_key
from ..services.ingestion import provenance
from ..services.resolution import DecisionEvent, manual_event, relation
from .api import Database

router = APIRouter(prefix="/api")


class Review(Input):
    action: Literal["COEXIST", "REJECT", "REPLACE"]
    rationale: str = Field(min_length=3, max_length=1000)


def require(db, model, key):
    row = db.get(model, key)
    if row is None:
        raise HTTPException(404, "Record not found.")
    return row


def event_view(row):
    return dict(id=row.id, memory_id=row.memory_id, conflict_id=row.conflict_id,
                action=row.action, created_at=row.created_at, **row.details)


@router.get("/resolutions")
def resolutions(db: Database):
    return [event_view(row) for row in db.scalars(select(DecisionEvent).order_by(DecisionEvent.created_at.desc()))]


@router.get("/conflicts/{id}")
def detail(id: UUID, db: Database):
    conflict = require(db, Conflict, id)
    def side(key):
        m = require(db, Memory, key)
        return {**MemoryRead.model_validate(m).model_dump(), **provenance(db, m)}
    return {"id": id, "reason": conflict.reason, "resolved": bool(manual_event(db, conflict)),
            "existing": side(conflict.existing_memory_id), "incoming": side(conflict.incoming_memory_id)}


@router.post("/conflicts/{id}/resolve")
def resolve(id: UUID, review: Review, db: Database):
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        c = require(db, Conflict, id)
        prior = manual_event(db, c)
        if prior:
            if prior.action == review.action and prior.details["reason"] == review.rationale:
                return event_view(prior)
            raise HTTPException(409, "This conflict already has a decision.")
        old, new = [require(db, Memory, key) for key in (c.existing_memory_id, c.incoming_memory_id)]
        if new.status != MemoryStatus.DISPUTED or old.status not in (MemoryStatus.ACTIVE, MemoryStatus.DISPUTED):
            raise HTTPException(409, "The claims have changed status.")
        siblings = db.scalars(select(Conflict).where(Conflict.incoming_memory_id == new.id, Conflict.id != id))
        pending = [s for s in siblings if not manual_event(db, s)]
        if pending and review.action != "COEXIST":
            raise HTTPException(409, "Review other competing claims for coexistence first.")
        before = {str(m.id): m.status.value for m in (old, new)}
        if review.action == "REPLACE":
            competing = db.scalars(select(Conflict).where(Conflict.existing_memory_id == old.id, Conflict.id != id))
            if any(not manual_event(db, row) for row in competing):
                raise HTTPException(409, "Another open dispute also depends on this version.")
            if (not old.context or context_key(old.context) != context_key(new.context) or not old.valid_from
                    or not new.valid_from or old.valid_from >= new.valid_from or old.valid_until or new.valid_until
                    or old.status != MemoryStatus.ACTIVE):
                raise HTTPException(409, "Replacement requires compatible scope and a later effective start.")
            old.valid_until = new.valid_from
            old.status = MemoryStatus.SUPERSEDED
            relation(db, new, old, "SUPERSEDES")
        if review.action == "COEXIST":
            relation(db, new, old, "COEXISTS_WITH")
        new.status = (MemoryStatus.REJECTED if review.action == "REJECT" else
                      MemoryStatus.DISPUTED if pending else MemoryStatus.ACTIVE)
        row = DecisionEvent(conflict_id=id, memory_id=new.id, action=review.action, details={
            "manual": True, "policy": "local.review", "reason": review.rationale, "existing_ids": [str(old.id)],
            "confidence_factors": {"incoming_score": new.confidence, "existing_score": old.confidence},
            "effective_from": new.valid_from.isoformat() if new.valid_from else None,
            "source_ids": [str(i) for i in new.source_ids + old.source_ids], "previous": before,
            "resulting": {str(m.id): m.status.value for m in (old, new)}})
        db.add(row)
        db.flush()
        return event_view(row)


@router.get("/memories/{id}/relationships")
def relationships(id: UUID, db: Database):
    require(db, Memory, id)
    edge = MemoryRelationship
    return [dict(kind=r.kind, from_memory_id=r.from_memory_id, to_memory_id=r.to_memory_id)
            for r in db.scalars(select(edge).where(or_(edge.from_memory_id == id, edge.to_memory_id == id)))]


@router.get("/memories/{id}/history", response_model=list[MemoryRead])
def history(id: UUID, db: Database):
    require(db, Memory, id)
    seen, frontier = {id}, {id}
    edge = MemoryRelationship
    while frontier:
        pairs = db.execute(select(edge.from_memory_id, edge.to_memory_id).where(
            edge.kind.in_(["SUPERSEDES", "MODIFIES"]),
            or_(edge.from_memory_id.in_(frontier), edge.to_memory_id.in_(frontier))))
        frontier = {key for pair in pairs for key in pair} - seen
        seen.update(frontier)
    return list(db.scalars(select(Memory).where(Memory.id.in_(seen)).order_by(Memory.valid_from, Memory.created_at)))
