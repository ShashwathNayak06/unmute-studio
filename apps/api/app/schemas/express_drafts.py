"""Structured Express drafts and text-only idea references."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator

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


ExpressFormat = Literal["post", "carousel", "faceless"]


class IdeaDraftInput(PostLanguage):
    idea_id: UUID
    format: ExpressFormat


class DraftInput(PostLanguage):
    format: ExpressFormat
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


Slide = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=600)
]


class CarouselBody(Wire):
    slides: list[Slide] = Field(min_length=2, max_length=10)

    @field_validator("slides")
    @classmethod
    def distinct_slides(cls, slides: list[str]) -> list[str]:
        if len(set(slides)) != len(slides) or any("\x00" in slide for slide in slides):
            raise ValueError("invalid_slides")
        return slides


class ScriptBody(Wire):
    script: str = Field(strict=True, min_length=1, max_length=4000)

    @field_validator("script")
    @classmethod
    def valid_script(cls, value: str) -> str:
        return CorrectedTurn.valid_text(value)


class CarouselDraft(PostLanguage):
    format: Literal["carousel"] = "carousel"
    body: CarouselBody
    asset_ids: list[UUID] = Field(default_factory=list, max_length=0)


class ScriptDraft(PostLanguage):
    format: Literal["faceless"] = "faceless"
    body: ScriptBody
    asset_ids: list[UUID] = Field(default_factory=list, max_length=0)


StructuredDraft = Annotated[PostDraft | CarouselDraft | ScriptDraft, Field(discriminator="format")]


class Flag(Wire):
    kind: Literal["unsupported_claim"] = "unsupported_claim"
    field: Literal["body.text", "body.slides", "body.script"] = "body.text"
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
