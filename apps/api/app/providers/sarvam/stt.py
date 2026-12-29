"""Short, inspected speech only. The caller owns the stream and verifies duration <= 30 s."""

from typing import BinaryIO, TypedDict

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import settings
from app.providers.sarvam.client import ProviderError, Transport
from app.schemas.express import language_tag, speech_model

_FORMATS = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/flac": "flac",
    "audio/mp4": "m4a",
    "audio/aac": "aac",
}


class Segment(TypedDict):
    text: str
    start_ms: int
    end_ms: int


class Transcript(TypedDict):
    transcript: str
    language: str | None
    segments: list[Segment]


class _Segment(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True, allow_inf_nan=False)
    text: str = Field(min_length=1)
    start: float = Field(ge=0, lt=30)
    end: float = Field(gt=0, le=30)


class _Response(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)
    transcript: str
    language_code: str | None = None
    segments: list[_Segment] | None = None

    @model_validator(mode="after")
    def check_times(self) -> "_Response":
        previous = 0
        for segment in self.segments or []:
            start, end = round(segment.start * 1000), round(segment.end * 1000)
            if not previous <= start < end:
                raise ValueError("invalid timing")
            previous = end
        return self


def _read_audio(speech: BinaryIO) -> bytes:
    # Scoped readers may return fewer bytes than requested before reaching EOF.
    limit = settings.max_upload_bytes
    audio = bytearray()
    try:
        while True:
            chunk = speech.read(min(65536, limit + 1 - len(audio)))
            if not isinstance(chunk, bytes) or len(audio) + len(chunk) > limit:
                raise ProviderError("unsupported_media")
            if not chunk:
                break
            audio.extend(chunk)
    except AttributeError, OSError, ValueError:
        raise ProviderError("unsupported_media") from None
    if not audio:
        raise ProviderError("empty_speech")
    return bytes(audio)


class SaarasSTT:
    def __init__(self, transport: Transport):
        self.transport = transport
        self.model = speech_model()

    def transcribe(self, speech: BinaryIO, mime: str, language: str | None = None) -> Transcript:
        media_type = mime.partition(";")[0].strip().lower() if isinstance(mime, str) else ""
        if media_type not in _FORMATS:
            raise ProviderError("unsupported_media")
        tag = language_tag(language) if language is not None else "unknown"
        audio = _read_audio(speech)

        raw = self.transport.post(
            "/speech-to-text",
            files={"file": (f"speech.{_FORMATS[media_type]}", audio, media_type)},
            data={
                "model": self.model,
                "mode": "transcribe",
                "language_code": "od-IN" if tag == "or-IN" else tag,
                "timestamp_granularity": "segment",
            },
        )
        try:
            result = _Response.model_validate(raw)
            code = result.language_code
            detected = None if code in (None, "unknown") else language_tag(code)
        except ValidationError, ProviderError:
            raise ProviderError("invalid_provider_response") from None
        if not result.transcript:
            raise ProviderError("empty_speech")
        return Transcript(
            transcript=result.transcript,
            language=detected,
            segments=[
                Segment(text=s.text, start_ms=round(s.start * 1000), end_ms=round(s.end * 1000))
                for s in result.segments or []
            ],
        )
