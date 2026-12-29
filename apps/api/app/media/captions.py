"""Caption cue validation and escaped WebVTT serialization."""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from typing import BinaryIO, Protocol

_LANGUAGE = re.compile(r"^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$")
_MAX_CUES = 2_000
_MAX_TEXT_CHARS = 2_000


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str
    language: str


class CaptionError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class TranscriptDraft:
    text: str
    language: str | None
    cues: tuple[Cue, ...]
    warnings: tuple[str, ...]


class SpeechToText(Protocol):
    def transcribe(self, speech: BinaryIO, mime: str, language: str | None = None) -> dict: ...


def validate_cues(cues: list[Cue] | tuple[Cue, ...], duration_ms: int) -> tuple[Cue, ...]:
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms <= 0:
        raise CaptionError("media_duration_invalid")
    if not isinstance(cues, (list, tuple)) or len(cues) > _MAX_CUES:
        raise CaptionError("caption_count_limit")
    previous_start = -1
    for cue in cues:
        if not isinstance(cue, Cue):
            raise CaptionError("caption_invalid")
        if (
            isinstance(cue.start_ms, bool)
            or isinstance(cue.end_ms, bool)
            or not isinstance(cue.start_ms, int)
            or not isinstance(cue.end_ms, int)
            or cue.start_ms < 0
            or cue.end_ms <= cue.start_ms
        ):
            raise CaptionError("caption_timing_invalid")
        if cue.end_ms > duration_ms:
            raise CaptionError("caption_out_of_bounds")
        if cue.start_ms < previous_start:
            raise CaptionError("caption_order_invalid")
        if not isinstance(cue.text, str) or not isinstance(cue.language, str):
            raise CaptionError("caption_text_or_language_missing")
        text = unicodedata.normalize("NFC", cue.text)
        if not text.strip() or len(text) > _MAX_TEXT_CHARS:
            raise CaptionError("caption_text_invalid")
        if any(unicodedata.category(char) == "Cc" and char not in "\n\t" for char in text):
            raise CaptionError("caption_text_invalid")
        if not _LANGUAGE.fullmatch(cue.language):
            raise CaptionError("caption_language_invalid")
        previous_start = cue.start_ms
    return tuple(cues)


def _timestamp(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{millis:03}"


def to_webvtt(cues: list[Cue] | tuple[Cue, ...], duration_ms: int) -> str:
    validated = validate_cues(cues, duration_ms)
    rows = ["WEBVTT", ""]
    for index, cue in enumerate(validated, start=1):
        safe_text = html.escape(
            unicodedata.normalize("NFC", cue.text).replace("-->", "→"), quote=False
        )
        safe_text = safe_text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
        rows.extend(
            (
                str(index),
                f"{_timestamp(cue.start_ms)} --> {_timestamp(cue.end_ms)}",
                safe_text,
                "",
            )
        )
    return "\n".join(rows)


def transcribe_speech(
    adapter: SpeechToText,
    speech: BinaryIO,
    mime: str,
    duration_ms: int,
    language: str | None = None,
) -> TranscriptDraft:
    """Consume Shreya's shared adapter; never invent word or lyric timing."""
    if not mime.startswith(("audio/", "video/")):
        raise CaptionError("caption_media_type_invalid")
    if duration_ms <= 0:
        raise CaptionError("media_duration_invalid")
    try:
        reply = adapter.transcribe(speech, mime, language)
    except Exception as exc:
        code = getattr(exc, "code", "stt_unavailable")
        raise CaptionError(code if isinstance(code, str) else "stt_unavailable") from None
    if not isinstance(reply, dict) or not isinstance(reply.get("transcript"), str):
        raise CaptionError("stt_response_invalid")
    transcript = unicodedata.normalize("NFC", reply["transcript"]).strip()
    if len(transcript) > 20_000:
        raise CaptionError("stt_response_invalid")
    if any(unicodedata.category(char) == "Cc" and char not in "\n\t\r" for char in transcript):
        raise CaptionError("stt_response_invalid")
    if not transcript:
        raise CaptionError("stt_response_empty")
    resolved_language = reply.get("language") or language
    if resolved_language is not None and (
        not isinstance(resolved_language, str) or not _LANGUAGE.fullmatch(resolved_language)
    ):
        resolved_language = None
    raw_segments = reply.get("segments")
    cues: list[Cue] = []
    if isinstance(raw_segments, list) and raw_segments:
        for segment in raw_segments:
            if not isinstance(segment, dict):
                cues = []
                break
            start, end, text = segment.get("start_ms"), segment.get("end_ms"), segment.get("text")
            if (
                not isinstance(start, int)
                or isinstance(start, bool)
                or not isinstance(end, int)
                or isinstance(end, bool)
                or not isinstance(text, str)
            ):
                cues = []
                break
            cues.append(Cue(start, end, text, resolved_language or "und"))
        if cues:
            validate_cues(cues, duration_ms)
    warnings = () if cues else ("transcript_timing_requires_review",)
    return TranscriptDraft(transcript, resolved_language, tuple(cues), warnings)
