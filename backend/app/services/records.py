from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from ..models import Entity, Memory, Source
from ..schemas.records import MemoryCreate, SourceCreate


class MissingSources(Exception):
    pass


def create_source(session: Session, data: SourceCreate) -> Source:
    source = Source(**data.model_dump())
    session.add(source)
    session.commit()
    return source


def list_sources(session: Session):
    return session.scalars(select(Source).order_by(Source.created_at.desc(), Source.id)).all()


def create_memory(session: Session, data: MemoryCreate) -> Memory:
    # The insert starts the write transaction and safely reuses a concurrent subject.
    # A failed provenance check rolls the entity insert back with the memory.
    with session.begin():
        session.execute(
            insert(Entity).values(name=data.subject).on_conflict_do_nothing(index_elements=["name"])
        )
        entity_id = session.scalar(select(Entity.id).where(Entity.name == data.subject))
        sources = session.scalars(select(Source).where(Source.id.in_(data.source_ids))).all()
        if len(sources) != len(data.source_ids):
            raise MissingSources
        memory = Memory(entity_id=entity_id, sources=list(sources),
                        **data.model_dump(exclude={"subject", "source_ids"}))
        session.add(memory)
    return memory


def memory_query():
    return select(Memory).options(joinedload(Memory.entity), selectinload(Memory.sources))


def list_memories(session: Session):
    return session.scalars(memory_query().order_by(Memory.created_at.desc(), Memory.id)).all()


def get_memory(session: Session, memory_id: UUID) -> Memory | None:
    return session.scalar(memory_query().where(Memory.id == memory_id))
