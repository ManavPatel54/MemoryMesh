"""Read-only workspace projections. No provider dependencies."""
from datetime import UTC, date, datetime, time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from .api import Database
from .resolutions import event_view, history, require
from ..models.records import Conflict, Entity, Memory, MemoryRelationship, MemoryStatus, Source
from ..models.ingestion import Submission
from ..schemas.records import MemoryRead, SourceRead
from ..services.records import memory_query
from ..services.resolution import DecisionEvent, manual_event
from ..services.temporal import visible
from ..services.ingestion import provenance
from ..services.questions import impact

router = APIRouter(prefix="/api")


@router.get("/graph")
def graph(db: Database, mode: Literal["current","history","historical"]="current", as_of: date | None=None,
          entity: str="", context: str="", status: MemoryStatus | None=None, limit: int=Query(80,ge=1,le=200)):
    if mode=="historical" and not as_of:
        raise HTTPException(422,"Select a historical date.")
    instant=datetime.combine(as_of,time.min,UTC) if mode=="historical" else datetime.now(UTC)
    query=memory_query().join(Entity)
    if entity:
        query=query.where(Entity.name.icontains(entity,autoescape=True))
    if context:
        query=query.where(func.lower(Memory.context)==context.strip().lower())
    if status:
        query=query.where(Memory.status==status)
    nodes, edges, ids = {}, {}, []
    def edge(a,b,kind):
        key=f"{a}/{kind}/{b}"
        edges[key]=dict(id=key,source=a,target=b,kind=kind)
    truncated=False
    for m in db.scalars(query.order_by(Memory.created_at.desc(),Memory.id).execution_options(yield_per=64)):
        if not visible(m,instant,mode=="historical",mode=="history"):
            continue
        if len(ids)==limit:
            truncated=True
            break
        ids.append(m.id)
        mid,eid=f"memory:{m.id}",f"entity:{m.entity_id}"
        nodes[mid]=dict(id=mid,kind="memory",label=m.value,record=MemoryRead.model_validate(m))
        nodes[eid]=dict(id=eid,kind="entity",label=m.subject)
        edge(eid,mid,"HAS_MEMORY")
        for s in m.sources:
            sid=f"source:{s.id}"
            nodes[sid]=dict(id=sid,kind="source",label=s.title,record=SourceRead.model_validate(s))
            edge(mid,sid,"SUPPORTED_BY")
    for r in db.scalars(select(MemoryRelationship).where(MemoryRelationship.from_memory_id.in_(ids),
                                                           MemoryRelationship.to_memory_id.in_(ids))):
        edge(f"memory:{r.from_memory_id}",f"memory:{r.to_memory_id}",r.kind)
    for c in db.scalars(select(Conflict).where(Conflict.incoming_memory_id.in_(ids),Conflict.existing_memory_id.in_(ids))):
        edge(f"memory:{c.incoming_memory_id}",f"memory:{c.existing_memory_id}","CONTRADICTS")
    return dict(nodes=list(nodes.values()),edges=list(edges.values()),truncated=truncated,limit=limit)


@router.get("/graph/memories/{id}")
def inspect(id: UUID,db: Database):
    m=require(db,Memory,id)
    conflicts=[]
    for c in db.scalars(select(Conflict).where(or_(Conflict.incoming_memory_id==id,Conflict.existing_memory_id==id))):
        prior=manual_event(db,c)
        sides=[require(db,Memory,key) for key in (c.existing_memory_id,c.incoming_memory_id)]
        conflicts.append(dict(reason=c.reason,resolved=bool(prior),decision=event_view(prior) if prior else None,
                              claims=[dict(value=v.value,confidence=v.confidence,sources=[s.title for s in v.sources]) for v in sides]))
    deps=impact(db,id)
    return dict(**provenance(db,m),history=[MemoryRead.model_validate(v) for v in history(id,db)],
                conflicts=conflicts,impact=[MemoryRead.model_validate(v) for v in db.scalars(memory_query().where(Memory.id.in_(deps)))])


@router.get("/analytics")
def analytics(db: Database):
    def count(model):
        return db.scalar(select(func.count()).select_from(model))
    statuses=dict(db.execute(select(Memory.status,func.count()).group_by(Memory.status)).all())
    resolved=db.scalar(select(func.count(func.distinct(DecisionEvent.conflict_id))).where(DecisionEvent.action!="DISPUTED"))
    outcomes=dict(db.execute(select(DecisionEvent.action,func.count()).group_by(DecisionEvent.action)).all())
    activity=[]
    daily=db.execute(select(func.date(Submission.created_at),func.count()).group_by(func.date(Submission.created_at))
                     .order_by(func.date(Submission.created_at).desc()).limit(7)).all()
    for s in db.scalars(select(Submission).order_by(Submission.created_at.desc()).limit(10)):
        activity.append(dict(kind="Ingestion",label=s.mode,at=s.created_at))
    for e,m in db.execute(select(DecisionEvent,Memory).join(Memory,Memory.id==DecisionEvent.memory_id)
                          .order_by(DecisionEvent.created_at.desc()).limit(10)):
        activity.append(dict(kind=e.action,label=m.subject+" · "+m.value,at=e.created_at))
    for m in db.scalars(memory_query().order_by(Memory.created_at.desc()).limit(5)):
        activity.append(dict(kind="Memory added",label=m.subject+" · "+m.value,at=m.created_at))
    return dict(total=sum(statuses.values()),statuses=statuses,entities=count(Entity),sources=count(Source),
                confidence=db.scalar(select(func.avg(Memory.confidence))),resolved=resolved,open=count(Conflict)-resolved,
                outcomes=outcomes,ingestion_days=dict(reversed(daily)),activity=sorted(activity,key=lambda v:v["at"],reverse=True)[:20])
