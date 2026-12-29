from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from langcodes import standardize_tag, tag_is_valid
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)


def language(value: str) -> str:
    if not tag_is_valid(value):
        raise ValueError("Invalid language")
    return standardize_tag(value)


Language = Annotated[str, Field(pattern=r"^[a-zA-Z0-9-]{2,64}$"), AfterValidator(language)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Identity(Wire):
    id: UUID
    email: str | None


class Rename(Wire):
    title: Title


class ProjectInput(Rename):
    mode: Literal["express", "perform", "discover"]
    language: Language


class ProjectUpdate(Wire):
    title: Title | None = None
    language: Language | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None for k in self.model_fields_set
        ):
            raise ValueError("Supply title or language")
        return self


class ProjectView(ProjectInput):
    head_revision_id: UUID | None
    id: UUID
    created_at: datetime
    archived_at: datetime | None
    status: Literal["draft", "processing", "failed", "archived"]
    job_status: Literal["queued", "running", "succeeded", "failed", "cancelled"] | None


class AssetView(Wire):
    id: UUID
    project_id: UUID
    kind: Literal["original", "derived"]
    mime: str
    size_bytes: int
    state: Literal["pending", "ready", "rejected"]


class Error(Wire):
    code: str
    message: str
    retryable: bool
    request_id: UUID


class Failure(Wire):
    error: Error


class Inspect(Wire):
    operation: Literal["inspect"]
    asset_id: UUID


class JobInput(Wire):
    operation: Literal["ping"]


class JobFlag(Wire):
    kind: Literal["personal_detail", "unsupported_claim"]
    field: str
    excerpt: str
    suggestion: str | None = None


class StorySuggestion(Wire):
    id: UUID
    title: Title
    story: str = Field(min_length=1, max_length=5000)
    language: Language
    grounded: bool
    source_quotes: list[str]


class JobResult(Wire):
    transcript: str | None = None
    performance: dict | None = None
    revision_id: UUID | None = None
    message_ids: list[UUID] | None = None
    asset_ids: list[UUID] | None = None
    idea_suggestions: list[StorySuggestion | str] | None = None
    flags: list[JobFlag] | None = None
    warnings: list[str] = Field(default_factory=list)


class JobView(Wire):
    created_at: datetime | None = None
    operation: Literal[
        "inspect",
        "express",
        "transcribe",
        "performance",
        "ping",
        "director_plan",
        "director_execute",
        "render",
        "interview",
        "localise",
        "narrate",
    ]
    progress: int | None = Field(None, ge=0, le=100)
    result: JobResult | None = None
    id: UUID
    project_id: UUID
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    error: Error | None = None


class Health(Wire):
    status: Literal["ok", "ready"]


class RevisionDraft(Wire):
    parent_id: UUID | None
    format: Literal["post", "carousel", "faceless", "performance"]
    language: Language
    body: dict
    asset_ids: list[UUID]


class Handoff(Wire):
    idea_id: UUID
    target_project_id: UUID
    language: Language
