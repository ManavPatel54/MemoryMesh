from datetime import UTC, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from ..models import MemoryStatus


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Title = Annotated[str, Field(min_length=1, max_length=200)]
Value = Annotated[str, Field(min_length=1, max_length=4000)]


class SourceCreate(Input):
    title: Title
    kind: str = Field(min_length=1, max_length=60)
    reference: str | None = Field(default=None, min_length=1, max_length=500)


class SourceRead(Output):
    id: UUID
    title: str
    kind: str
    reference: str | None
    created_at: AwareDatetime


class MemoryCreate(Input):
    subject: Title
    attribute: str = Field(min_length=1, max_length=120)
    value: Value
    context: Value | None = None
    source_ids: list[UUID] = Field(min_length=1, max_length=50)
    confidence: float = Field(ge=0, le=1, strict=True)
    valid_from: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    valid_until: AwareDatetime | None = None

    @field_validator("source_ids")
    @classmethod
    def unique_sources(cls, ids: list[UUID]) -> list[UUID]:
        if len(ids) != len(set(ids)):
            raise ValueError("Source IDs must be unique.")
        return ids

    @model_validator(mode="after")
    def chronological_interval(self) -> Self:
        if self.valid_until is not None and self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be later than valid_from.")
        return self


class MemoryRead(Output):
    id: UUID
    entity_id: UUID
    subject: str
    attribute: str
    value: str
    context: str | None
    source_ids: list[UUID]
    confidence: float
    valid_from: AwareDatetime | None
    valid_until: AwareDatetime | None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    status: MemoryStatus
