from datetime import datetime
from typing import Literal
from uuid import UUID

from app.schemas.director import Cue
from app.schemas.platform import Language, Wire
from app.services.staging import StagedArtifact
from pydantic import Field, StrictBool, model_validator


class MediaResult(Wire):
    outputs: list[StagedArtifact]
    warnings: list[str] = Field(default_factory=list)


class Render(Wire):
    operation: Literal["render"]
    format: Literal["text", "carousel", "performance", "faceless"]
    revision_id: UUID
    approval_id: UUID
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = "9:16"
    template_id: Literal["minimal", "story", "lesson"] = "minimal"
    narration_asset_id: UUID | None = None
    fixture: Literal["en", "hi", "kn"] | None = None
    captions_reviewed: StrictBool = False

    @model_validator(mode="after")
    def sources(self):
        if self.format == "faceless":
            if not self.captions_reviewed or bool(self.fixture) == bool(self.narration_asset_id):
                raise ValueError("Choose one reviewed narration")
        elif (
            self.fixture
            or self.narration_asset_id
            or self.captions_reviewed
            or self.template_id != "minimal"
            or self.aspect_ratio != ("1:1" if self.format == "carousel" else "9:16")
        ):
            raise ValueError("Text takes no media options")
        return self


class Consent(Wire):
    output_id: UUID
    asset_ids: list[UUID] = Field(min_length=1, max_length=1)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    confirm: StrictBool
    consent_id: UUID | None = None


class OutputView(Wire):
    slide_index: int | None = None
    id: UUID
    job_id: UUID
    asset_id: UUID
    revision_id: UUID
    format: str
    language: Language
    sha256: str
    size_bytes: int
    fixture: bool
    duration_ms: int | None
    ratio: str | None
    template_id: str | None
    created_at: datetime
    consent_id: UUID | None


class Narration(Wire):
    synthetic: bool = False
    asset_id: UUID | None
    fixture: Literal["en", "hi", "kn"] | None
    captions: list[Cue]
    language: Language
    duration_ms: int


class Workspace(Wire):
    revision_id: UUID | None
    approval_id: UUID | None
    outputs: list[OutputView]
    narrations: list[Narration]
