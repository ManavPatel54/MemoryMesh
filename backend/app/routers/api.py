from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_session
from ..schemas.records import MemoryCreate, MemoryRead, SourceCreate, SourceRead
from ..services import records

router = APIRouter(prefix="/api")
Database = Annotated[Session, Depends(get_session)]


@router.get("/health")
def health(db: Database) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@router.post("/sources", response_model=SourceRead, status_code=201)
def create_source(data: SourceCreate, db: Database):
    return records.create_source(db, data)


@router.get("/sources", response_model=list[SourceRead])
def list_sources(db: Database):
    return records.list_sources(db)


@router.post("/memories", response_model=MemoryRead, status_code=201)
def create_memory(data: MemoryCreate, db: Database):
    try:
        return records.create_memory(db, data)
    except records.MissingSources:
        raise HTTPException(422, "One or more source IDs do not exist.") from None


@router.get("/memories", response_model=list[MemoryRead])
def list_memories(db: Database):
    return records.list_memories(db)


@router.get("/memories/{id}", response_model=MemoryRead)
def get_memory(id: UUID, db: Database):
    memory = records.get_memory(db, id)
    if memory is None:
        raise HTTPException(404, "Memory not found.")
    return memory
