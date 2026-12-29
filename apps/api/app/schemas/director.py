from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from app.schemas.platform import JobView, Language, Wire
from app.schemas.revisions import TextDraft
from pydantic import Field, field_validator, model_validator


class Confirmation(Wire):
    confirm: Literal[True]

    @field_validator("confirm", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Explicit confirmation required")
        return value


class Turn(Wire):
    text: str | None = Field(None, max_length=4000)
    asset_id: UUID | None = None
    language: Language
    base_revision_id: UUID | None = None

    @model_validator(mode="after")
    def valid_turn(self):
        if self.text is not None and (not self.text.strip() or "\0" in self.text):
            raise ValueError("Invalid text")
        if not self.text and not self.asset_id:
            raise ValueError("Missing input")
        return self


class Transcribe(Wire):
    op: Literal["transcribe"]
    asset_id: UUID


class Draft(Wire):
    op: Literal["draft"]
    format: Literal["post", "carousel", "faceless", "performance"]


class Translate(Wire):
    op: Literal["translate"]
    target_language: Language


class Narrate(Wire):
    op: Literal["narrate"]
    language: Language


class Render(Wire):
    op: Literal["render"]
    format: Literal["post", "carousel", "faceless", "performance"]


Step = Annotated[Transcribe | Draft | Translate | Narrate | Render, Field(discriminator="op")]


class Plan(Wire):
    steps: list[Step] = Field(min_length=1, max_length=5)


class AssetRef(Wire):
    asset_id: UUID
    project_id: UUID
    mime: str
    size_bytes: int
    sha256: str


class WorkflowRequest(Wire):
    job_id: UUID
    project_id: UUID
    intent: Literal["plan", "transcribe", "express", "localise", "narrate"]
    language: Language
    messages: list[str]
    preferences: dict = Field(default_factory=dict, exclude=True)
    assets: list[AssetRef]
    base_revision_id: UUID | None
    draft: TextDraft | None
    target_language: Language | None = None


class Cue(Wire):
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(gt=0, strict=True)
    text: str = Field(min_length=1, max_length=72)
    language: Language


class MediaRequest(Wire):
    job_id: UUID
    project_id: UUID
    operation: Literal["carousel", "faceless", "performance"]
    sources: list[AssetRef]
    revision_id: UUID
    ratio: Literal["9:16", "1:1", "16:9"] = "9:16"
    template_id: Literal["minimal", "story", "lesson"] = "minimal"
    captions: list[Cue] = Field(default_factory=list, max_length=120)


class WorkflowResult(Wire):
    assistant_text: str | None = Field(None, max_length=4000)
    draft: TextDraft | None = None
    proposed_steps: list[Step] | None = Field(None, min_length=1, max_length=5)


class MessageView(Wire):
    channel: Literal["director"]
    language: Language
    id: UUID
    role: Literal["user", "assistant"]
    text: str
    created_at: datetime
    job: JobView
    fixture: bool
    base_revision_id: UUID | None
    plan: Plan | None
    draft: TextDraft | None
    execution_id: UUID | None


class Messages(Wire):
    items: list[MessageView]
    next_cursor: UUID | None
    fixture: bool
    available: bool
