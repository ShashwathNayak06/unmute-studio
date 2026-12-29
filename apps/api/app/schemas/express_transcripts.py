from typing import Literal
from uuid import UUID

from app.providers.sarvam.client import ProviderError
from app.schemas.express import language_tag
from app.schemas.platform import Language, Wire
from pydantic import field_validator


class TranscriptInput(Wire):
    asset_id: UUID
    language: Language

    @field_validator("language")
    @classmethod
    def supported(cls, value: str) -> str:
        try:
            return language_tag(value)
        except ProviderError:
            raise ValueError("unsupported_language") from None


class TranscriptResult(Wire):
    message_ids: list[UUID] | None = None
    transcript: str | None = None


class TranscriptJob(Wire):
    id: UUID
    project_id: UUID
    operation: Literal["transcribe"]
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    result: TranscriptResult | None = None
