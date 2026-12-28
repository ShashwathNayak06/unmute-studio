"""Private profile contract and unsaved, text-only style proposals."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.providers.sarvam.client import ProviderError
from app.schemas.express import language_tag

Tone = Annotated[str, StringConstraints(max_length=100)]
Story = Annotated[str, StringConstraints(max_length=400)]
Word = Annotated[str, StringConstraints(min_length=1, max_length=64)]
ConsentState = Literal["unset", "disabled", "enabled"]


class Preferences(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    tone: Tone
    vocabulary: list[Word] = Field(max_length=30)
    storytelling: Story
    languages: list[str] = Field(max_length=23)

    @field_validator("languages")
    @classmethod
    def normalize(cls, values: list[str]) -> list[str]:
        try:
            return list(dict.fromkeys(language_tag(value) for value in values))
        except ProviderError:
            raise ValueError("unsupported_language") from None

    @field_validator("vocabulary")
    @classmethod
    def unique(cls, words: list[str]) -> list[str]:
        return list(dict.fromkeys(words))


class Profile(Preferences):
    learning_consent: bool


class StyleSample(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    text: str = Field(min_length=1, max_length=4000)
    language: str = Field(min_length=2, max_length=64)


class StyleProposal(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    tone: Tone = Field(min_length=1)
    vocabulary: list[Word] = Field(max_length=8)
    storytelling: Story = Field(min_length=1)
