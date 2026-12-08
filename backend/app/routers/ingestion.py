from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from ..services.resolution import manual_event
from ..models import Conflict
from ..schemas.ingestion import ConflictRead, HistoryItem, Ingest, Provenance, Receipt, Search, SearchResults
from ..services import ingestion, semantic
from ..services.records import get_memory
from .api import Database

router = APIRouter(prefix="/api")


@router.get("/ingestion/config")
def config(request: Request):
    state = request.app.state
    return {"provider_mode": state.settings.ai_mode, "extraction_model": state.providers.extraction.model,
            "embedding_model": state.providers.embeddings.identity, "dimensions": state.providers.embeddings.dimensions}


@router.post("/ingest", response_model=Receipt)
def ingest(data: Ingest, request: Request, db: Database):
    state = request.app.state
    try:
        return ingestion.ingest(db, state.settings, state.providers, data)
    except ingestion.SourceNotFound:
        raise HTTPException(422, "Source does not exist.") from None


@router.get("/ingestion/history", response_model=list[HistoryItem])
def history(db: Database, limit: int = Query(50, ge=1, le=200)):
    return ingestion.history(db, limit)


@router.post("/memories/search", response_model=SearchResults)
def search(data: Search, request: Request, db: Database):
    state = request.app.state
    return semantic.search(db, state.providers.embeddings, state.settings, data)


@router.get("/memories/{id}/sources", response_model=Provenance)
def provenance(id: UUID, db: Database):
    memory = get_memory(db, id)
    if not memory:
        raise HTTPException(404, "Memory not found.")
    return ingestion.provenance(db, memory)


@router.get("/conflicts", response_model=list[ConflictRead])
def conflicts(db: Database):
    rows = db.scalars(select(Conflict).order_by(Conflict.created_at.desc(), Conflict.id))
    return [{"id": c.id, "existing_memory_id": c.existing_memory_id, "incoming_memory_id": c.incoming_memory_id,
             "resolved": bool(manual_event(db, c)), "reason": c.reason, "created_at": c.created_at} for c in rows]
