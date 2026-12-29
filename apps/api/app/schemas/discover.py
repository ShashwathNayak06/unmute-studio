"""Pydantic wire schemas for Discover Mode, Idea Bank and Multilingual endpoints.

Owner: Sachit (Discover & Multilingual Content).
All schemas inherit Wire (extra="forbid", from_attributes=True) per repo conventions.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from app.schemas.platform import Error, Language, StorySuggestion, Title, Wire
from pydantic import Field, StringConstraints, model_validator

StoryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
TurnText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
VoiceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]

DiscoverOperation = Literal["interview", "localise", "narrate"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class DiscoverTurnRequest(Wire):
    text: TurnText | None = None
    asset_id: UUID | None = None
    language: Language
    base_revision_id: UUID | None = None
    speak_reply: bool = False
    voice: VoiceId | None = None

    @model_validator(mode="after")
    def require_input(self) -> "DiscoverTurnRequest":
        if self.text is None and self.asset_id is None:
            raise ValueError("Provide text or asset_id.")
        if self.speak_reply and self.voice is None:
            raise ValueError("Provide voice when speak_reply is true.")
        return self


class LocaliseRequest(Wire):
    revision_id: UUID
    target_language: Language


class NarrationRequest(Wire):
    revision_id: UUID
    voice: VoiceId


class IdeaInput(Wire):
    project_id: UUID
    title: Title
    story: StoryText
    language: Language


class IdeaUpdate(Wire):
    expected_version: int = Field(ge=1)
    title: Title | None = None
    story: StoryText | None = None

    @model_validator(mode="after")
    def require_change(self) -> "IdeaUpdate":
        if self.title is None and self.story is None:
            raise ValueError("Provide title or story to update.")
        return self


class IdeaView(Wire):
    id: UUID
    project_id: UUID
    title: str
    story: str
    language: Language
    version: int
    created_at: datetime
    updated_at: datetime


class IdeaPage(Wire):
    items: list[IdeaView]
    next_cursor: UUID | None = None


class DiscoverMessageView(Wire):
    id: UUID
    role: Literal["user", "assistant"]
    language: Language
    text: str
    created_at: datetime


class DiscoverMessagePage(Wire):
    items: list[DiscoverMessageView]


class IdeaHandoffInput(Wire):
    target_project_id: UUID


class IdeaHandoffView(Wire):
    idea_id: UUID
    source_project_id: UUID
    target_project_id: UUID
    title: str
    story: str
    language: Language


class FlagView(Wire):
    kind: Literal["personal_detail", "unsupported_claim"]
    field: str
    excerpt: str
    suggestion: str | None = None


class DiscoverResultView(Wire):
    revision_id: UUID | None = None
    message_ids: list[UUID] | None = None
    asset_ids: list[UUID] | None = None
    idea_suggestions: list[StorySuggestion | str] | None = None
    flags: list[FlagView] | None = None
    warnings: list[str] = Field(default_factory=list)


class DiscoverJobView(Wire):
    id: UUID
    project_id: UUID
    operation: DiscoverOperation
    status: JobStatus
    progress: int | None = Field(default=None, ge=0, le=100)
    result: DiscoverResultView | None = None
    error: Error | None = None
