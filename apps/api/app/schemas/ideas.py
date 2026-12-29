from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.schemas.platform import Language, Title, Wire
from pydantic import Field, field_validator


class IdeaFields(Wire):
    title: Title
    story: str = Field(min_length=1, max_length=5000)

    @field_validator("title", "story")
    @classmethod
    def valid_text(cls, value: str) -> str:
        if not value.strip() or "\0" in value:
            raise ValueError("Invalid text")
        return value


class IdeaCreate(IdeaFields):
    language: Language


@dataclass(frozen=True)
class IdeaRecord:
    id: UUID
    owner_id: UUID
    project_id: UUID
    title: str
    story: str
    language: str
    version: int
    created_at: datetime
    updated_at: datetime
    source_archived: bool = False


@dataclass(frozen=True)
class ProjectSummary:
    id: UUID
    owner_id: UUID
    mode: str
    language: str
    archived: bool = False
