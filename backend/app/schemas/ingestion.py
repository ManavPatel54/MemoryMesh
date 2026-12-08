from datetime import UTC, date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, field_validator, model_validator

from .records import Input, MemoryRead, SourceCreate, SourceRead, Title, Value


def iso_time(value):
    if isinstance(value, str):
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), datetime.min.time(), UTC)
        return datetime.fromisoformat(value)
    if value is not None and not isinstance(value, (str, datetime)):
        raise ValueError("Use an ISO date or timestamp with offset.")
    return value


class Claim(Input):
    operation: Literal['ASSERT','UPDATE','CORRECTION','PARTIAL_UPDATE'] = 'ASSERT'
    previous_value: Value | None = None
    subject: Title
    attribute: str = Field(min_length=1, max_length=120)
    value: Value
    context: Value | None = None
    valid_from: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    evidence: Value

    @field_validator("valid_from", "valid_until", mode="before")
    @classmethod
    def parse_time(cls, value):
        return iso_time(value)

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        if self.valid_from and self.valid_until and self.valid_from >= self.valid_until:
            raise ValueError("Validity end must follow the start.")
        return self


class Extraction(Input):
    facts: list[Claim] = Field(max_length=32)


class Ingest(Input):
    model_config = ConfigDict(str_strip_whitespace=False)
    text: str = Field(min_length=1, max_length=16000)
    source_id: UUID | None = None
    source: SourceCreate | None = None
    reliability: float = Field(default=0.5, ge=0, le=1, strict=True)
    effective_from: AwareDatetime | None = None

    @field_validator("effective_from", mode="before")
    @classmethod
    def parse_effective(cls, value):
        return iso_time(value)

    @model_validator(mode="after")
    def valid_input(self) -> Self:
        if not self.text.strip() or (self.source_id is None) == (self.source is None):
            raise ValueError("Provide text and exactly one of source or source_id.")
        return self


class Search(Input):
    context: Value | None = None
    as_of: date | None = None
    query: Value
    subject: Title | None = None
    attribute: Title | None = None
    min_similarity: float | None = Field(default=None, ge=0, le=1)
    limit: int = Field(default=10, ge=1, le=100)


class Decision(Claim):
    policy: str | None = None
    checks: dict[str,bool] = Field(default_factory=dict)
    source_reliability: float | None = None
    resolution_action: str | None = None
    affected_ids: list[UUID] = Field(default_factory=list)
    memory_id: UUID
    source_id: UUID
    outcome: Literal["created", "duplicate", "potential_conflict"]
    explanation: str
    confidence: float
    previous_confidence: float | None = None
    confidence_factors: dict[str, float]


class Receipt(Input):
    submission_id: UUID
    provider_mode: str
    extraction_model: str
    embedding_model: str
    extracted_facts: list[Decision]
    created_memories: list[UUID]
    duplicate_memories: list[UUID]
    potential_conflicts: list[UUID]
    warnings: list[str]
    processing_ms: float
    replayed: bool = False


class HistoryItem(Input):
    submission_id: UUID
    submitted_at: AwareDatetime
    source_title: str
    provider_mode: str
    facts: int
    conflicts: int
    warnings: list[str]


class SearchHit(Input):
    memory: MemoryRead
    similarity: float


class SearchResults(Input):
    embedding_model: str
    dimensions: int
    results: list[SearchHit]


class EvidenceRead(Input):
    submission_id: UUID
    source_id: UUID
    submitted_at: AwareDatetime
    excerpt: str
    reliability: float


class Provenance(Input):
    sources: list[SourceRead]
    evidence: list[EvidenceRead]


class ConflictRead(Input):
    resolved: bool = False
    id: UUID
    existing_memory_id: UUID
    incoming_memory_id: UUID
    reason: str
    created_at: AwareDatetime
