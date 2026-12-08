from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text

from .api import Database
from ..schemas.records import Input
from ..services.dependencies import supported, link
from ..services.questions import InvalidDate, Question, answer, impact
from ..services.records import get_memory

router = APIRouter(prefix="/api")


@router.post("/query")
def query(body: Question, request: Request, db: Database):
    try:
        return answer(db, request.app.state, body)
    except InvalidDate:
        raise HTTPException(422, "Invalid historical date.") from None


class Dependency(Input):
    target_id: UUID


@router.post("/memories/{id}/dependencies")
def dependency(id: UUID, body: Dependency, db: Database):
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        source, target = (get_memory(db,i) for i in (id,body.target_id))
        if not source or not target:
            raise HTTPException(404,"Memory not found.")
        if not supported(db,source,target):
            raise HTTPException(422,"An explicit dependency assertion with a matching source excerpt is required.")
        link(db,source,target)
    return {"from_id":id,"to_id":body.target_id,"kind":"DEPENDS_ON"}


@router.get("/memories/{id}/impact")
def potential_impact(id: UUID, db: Database):
    if not get_memory(db,id):
        raise HTTPException(404,"Memory not found.")
    return {"potentially_affected_ids":impact(db,id)}
