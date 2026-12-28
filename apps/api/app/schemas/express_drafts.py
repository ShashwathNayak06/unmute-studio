"""Post-only portion of the draft contract. Never trust client profile or owner fields."""

from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.providers.sarvam.client import ProviderError
from app.schemas.express import language_tag
from app.schemas.platform import Error, Language, Wire


class PostLanguage(Wire):
    language: Language

    @field_validator("language")
    @classmethod
    def supported(cls, value: str) -> str:
        try:
            return language_tag(value)
        except ProviderError:
            raise ValueError("unsupported_language") from None


class CorrectedTurn(PostLanguage):
    text: str = Field(min_length=1, max_length=4000, strict=True)
    base_revision_id: UUID | None = None

    @field_validator("text")
    @classmethod
    def valid_text(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid_text")
        return value


class DraftInput(PostLanguage):
    format: Literal["post"]
    turn: CorrectedTurn

    @model_validator(mode="after")
    def same_language(self):
        if self.turn.language != self.language:
            raise ValueError("language_mismatch")
        return self


class PostBody(Wire):
    text: str = Field(strict=True, min_length=1, max_length=12000)

    @field_validator("text")
    @classmethod
    def valid_text(cls, value: str) -> str:
        return CorrectedTurn.valid_text(value)


class PostDraft(PostLanguage):
    format: Literal["post"] = "post"
    body: PostBody
    asset_ids: list[UUID] = Field(default_factory=list, max_length=0)


class Flag(Wire):
    kind: Literal["unsupported_claim"] = "unsupported_claim"
    field: Literal["body.text"] = "body.text"
    excerpt: str = Field(min_length=1, max_length=160)
    suggestion: str


class DraftResult(Wire):
    revision_id: UUID
    flags: list[Flag]
    warnings: list[str]


class DraftJob(Wire):
    id: UUID
    project_id: UUID
    operation: Literal["express"]
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    result: DraftResult | None = None
    error: Error | None = None
