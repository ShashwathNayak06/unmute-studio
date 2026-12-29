from datetime import datetime
from typing import Literal
from uuid import UUID

from app.schemas.platform import Language, Wire
from pydantic import Field, field_validator


class TextBody(Wire):
    text: str = Field(min_length=1, max_length=20000)

    @field_validator("text")
    @classmethod
    def nonblank(cls, text: str) -> str:
        if not text.strip() or "\x00" in text:
            raise ValueError("Invalid draft text")
        return text


class TextDraft(Wire):
    format: Literal["post"]
    language: Language
    body: TextBody
    asset_ids: list[UUID] = Field(max_length=0)


class RevisionBase(Wire):
    parent_id: UUID | None


class RevisionInput(RevisionBase):
    draft: TextDraft


class RevisionView(RevisionBase):
    id: UUID
    project_id: UUID
    version: int
    created_at: datetime
    restored_from_id: UUID | None
    draft: TextDraft | None
    export_asset_ids: list[UUID] = Field(default_factory=list)


class RevisionPage(Wire):
    items: list[RevisionView]
    next_cursor: UUID | None
