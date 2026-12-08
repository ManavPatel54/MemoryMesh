from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .records import Record, UtcTime


class Submission(Record, Base):
    __tablename__ = "ingestion_submissions"
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    original_text: Mapped[str] = mapped_column(Text)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"), index=True)
    reliability: Mapped[float]
    mode: Mapped[str]
    extraction_model: Mapped[str]
    effective_from: Mapped[datetime | None] = mapped_column(UtcTime)
    result: Mapped[dict] = mapped_column(JSON)


class Evidence(Record, Base):
    __tablename__ = "memory_evidence"
    submission_id: Mapped[UUID] = mapped_column(ForeignKey("ingestion_submissions.id"), index=True)
    memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), index=True)
    claim: Mapped[dict] = mapped_column(JSON)


class Embedding(Base):
    __tablename__ = "memory_embeddings"
    __table_args__ = (Index("ix_embedding_input", "model", "dimensions", "input_hash"),)
    memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), primary_key=True)
    model: Mapped[str] = mapped_column(String(512), primary_key=True)
    dimensions: Mapped[int] = mapped_column(primary_key=True)
    vector: Mapped[list[float]] = mapped_column(JSON)
    input_hash: Mapped[str | None] = mapped_column(String(64))
