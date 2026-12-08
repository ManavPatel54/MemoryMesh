from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, String, Table,
    Text, UniqueConstraint, Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from ..database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class UtcTime(TypeDecorator):
    """SQLite stores naive UTC. The API always receives aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("A UTC offset is required.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


class MemoryStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    DISPUTED = "DISPUTED"
    REJECTED = "REJECTED"


class Record:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(UtcTime, default=utc_now)


class Entity(Record, Base):
    __tablename__ = "entities"
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Source(Record, Base):
    __tablename__ = "sources"
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(60))
    reference: Mapped[str | None] = mapped_column(String(500))


memory_sources = Table(
    "memory_sources", Base.metadata,
    Column("memory_id", Uuid, ForeignKey("memories.id"), primary_key=True),
    Column("source_id", Uuid, ForeignKey("sources.id"), primary_key=True, index=True),
)


class Memory(Record, Base):
    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1"),
        CheckConstraint("valid_until IS NULL OR valid_until > valid_from"),
        Index("ix_memories_subject_attribute", "entity_id", "attribute"),
        Index("ix_memories_created_id", "created_at", "id"),
    )
    entity_id: Mapped[UUID] = mapped_column(ForeignKey("entities.id"))
    entity: Mapped[Entity] = relationship()
    attribute: Mapped[str] = mapped_column(String(120))
    value: Mapped[str] = mapped_column(Text)
    context: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[list[Source]] = relationship(secondary=memory_sources, order_by="Source.id")
    confidence: Mapped[float]
    valid_from: Mapped[datetime | None] = mapped_column(UtcTime)
    valid_until: Mapped[datetime | None] = mapped_column(UtcTime)
    updated_at: Mapped[datetime] = mapped_column(UtcTime, default=utc_now, onupdate=utc_now)
    status: Mapped[MemoryStatus] = mapped_column(
        Enum(MemoryStatus, native_enum=False, create_constraint=True),
        default=MemoryStatus.ACTIVE, index=True,
    )

    @property
    def subject(self) -> str:
        return self.entity.name

    @property
    def source_ids(self) -> list[UUID]:
        return [source.id for source in self.sources]


class Conflict(Record, Base):
    __tablename__ = "conflicts"
    __table_args__ = (CheckConstraint("existing_memory_id <> incoming_memory_id"),)
    existing_memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), index=True)
    incoming_memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)


class MemoryRelationship(Record, Base):
    __tablename__ = "memory_relationships"
    __table_args__ = (
        CheckConstraint("from_memory_id <> to_memory_id"),
        UniqueConstraint("from_memory_id", "to_memory_id", "kind"),
    )
    from_memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"))
    to_memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), index=True)
    kind: Mapped[str] = mapped_column(String(60))


class ResolutionEvent(Record, Base):
    __tablename__ = "resolution_events"
    conflict_id: Mapped[UUID] = mapped_column(ForeignKey("conflicts.id"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    rationale: Mapped[str] = mapped_column(Text)
