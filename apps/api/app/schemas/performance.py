from typing import Literal
from uuid import UUID

from app.media.captions import Cue
from app.schemas.platform import Language, Wire
from pydantic import Field, model_validator


class Track(Wire):
    asset_id: UUID
    role: Literal["video", "instrumental", "vocal", "other"]


class Performance(Wire):
    parent_id: UUID | None
    tracks: list[Track] = Field(min_length=1, max_length=8)
    aspect_ratio: Literal["9:16", "16:9", "1:1", "4:5"]
    enhance: bool
    offset_ms: int | None = Field(default=None, ge=-120000, le=120000)
    start_ms: int = Field(default=0, ge=0)
    end_ms: int | None = Field(default=None, gt=0)
    transcribe: bool = False
    language: Language = "en-IN"

    @model_validator(mode="after")
    def unique(self):
        if (
            len({t.asset_id for t in self.tracks}) != len(self.tracks)
            or self.end_ms is not None
            and self.end_ms <= self.start_ms
        ):
            raise ValueError("invalid tracks or trim")
        return self


class Review(Wire):
    captions: list[Cue] = Field(max_length=200)
    confirm: Literal[True]
