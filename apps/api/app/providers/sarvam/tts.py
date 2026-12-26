"""Sarvam Bulbul TTS adapter implementing the shared Narration protocol.

Owner: Sachit (Discover & Multilingual Content).
Verified against Sarvam AI REST API (POST /text-to-speech) and sarvamai 0.1.52 types.
"""

import base64
import binascii
import hashlib
import io
import logging
import os
import re
import wave

from app.providers.sarvam.client import ProviderError, Transport

logger = logging.getLogger(__name__)

TTS_PATH = "/text-to-speech"
DEFAULT_TTS_MODEL = "bulbul:v3"
DEFAULT_CODEC = "wav"
MAX_TTS_CHARS = 2500

SUPPORTED_TTS_MODELS = frozenset({"bulbul:v3", "bulbul:v4-flash"})

BULBUL_LANGUAGES = frozenset(
    {
        "bn-IN",
        "en-IN",
        "gu-IN",
        "hi-IN",
        "kn-IN",
        "ml-IN",
        "mr-IN",
        "od-IN",
        "pa-IN",
        "ta-IN",
        "te-IN",
    }
)

# Verified named speakers for bulbul:v3 (from sarvamai 0.1.52).
BULBUL_V3_SPEAKERS = frozenset(
    {
        "aditya",
        "ritu",
        "priya",
        "neha",
        "rahul",
        "pooja",
        "rohan",
        "simran",
        "kavya",
        "amit",
        "dev",
        "ishita",
        "shreya",
        "ratan",
        "varun",
        "manan",
        "sumit",
        "roopa",
        "kabir",
        "aayan",
        "shubh",
        "ashutosh",
        "advait",
        "anand",
        "tanya",
        "tarun",
        "sunny",
        "mani",
        "gokul",
        "vijay",
        "shruti",
        "suhani",
        "mohit",
        "kavitha",
        "rehan",
        "soham",
        "rupali",
    }
)

# Verified persona voice format for bulbul:v4-flash (e.g. simran_hi_narration).
_V4_PERSONA_PATTERN = re.compile(
    r"^[a-z0-9]+_(bn|en|enhi|gu|hi|kn|mr|pa|ta|te)_[a-z0-9_]+$"
)

# Explicit mapping from internal BCP-47 / ISO-639 tags to verified Bulbul tags.
# Note: ISO 639-1 uses "or" for Odia, whereas Sarvam expects "od-IN".
_LANGUAGE_ALIASES: dict[str, str] = {
    **{tag.lower(): tag for tag in BULBUL_LANGUAGES},
    **{tag.split("-")[0].lower(): tag for tag in BULBUL_LANGUAGES},
    "or": "od-IN",
    "or-in": "od-IN",
}

_CODEC_MIME_TYPES: dict[str, str] = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "opus": "audio/opus",
}


def resolve_tts_language(tag: str) -> str:
    """Map an internal language tag to a verified Bulbul TTS language code."""
    if not isinstance(tag, str) or not tag.strip():
        raise ProviderError("unsupported_language")
    normalised = _LANGUAGE_ALIASES.get(tag.strip().lower())
    if normalised is None:
        raise ProviderError("unsupported_language")
    return normalised


def validate_voice(voice: str, model: str) -> str:
    """Validate speaker/persona ID against the selected Bulbul model."""
    if not isinstance(voice, str) or not voice.strip():
        raise ProviderError("unsupported_voice")
    candidate = voice.strip().lower()
    if model == "bulbul:v3":
        if candidate not in BULBUL_V3_SPEAKERS:
            raise ProviderError("unsupported_voice")
        return candidate
    if model == "bulbul:v4-flash":
        if not _V4_PERSONA_PATTERN.match(candidate):
            raise ProviderError("unsupported_voice")
        return candidate
    raise ProviderError("invalid_request")


def _decode_audio_chunks(raw_audios: object) -> list[bytes]:
    if not isinstance(raw_audios, list) or not raw_audios:
        raise ProviderError("invalid_provider_response")
    chunks: list[bytes] = []
    for item in raw_audios:
        if not isinstance(item, str) or not item.strip():
            raise ProviderError("invalid_provider_response")
        try:
            decoded = base64.b64decode(item, validate=True)
        except (binascii.Error, ValueError):
            raise ProviderError("invalid_provider_response") from None
        if not decoded:
            raise ProviderError("invalid_provider_response")
        chunks.append(decoded)
    return chunks


def _assemble_wav_chunks(chunks: list[bytes]) -> tuple[bytes, int]:
    """Concatenate WAV chunks safely via stdlib wave and measure exact duration_ms."""
    params: tuple[int, int, int] | None = None
    total_frames = 0
    pcm_parts: list[bytes] = []

    for chunk in chunks:
        try:
            with wave.open(io.BytesIO(chunk), "rb") as reader:
                chunk_params = (
                    reader.getnchannels(),
                    reader.getsampwidth(),
                    reader.getframerate(),
                )
                if chunk_params[0] <= 0 or chunk_params[1] <= 0 or chunk_params[2] <= 0:
                    raise ProviderError("invalid_provider_response")
                if params is None:
                    params = chunk_params
                elif chunk_params != params:
                    raise ProviderError("invalid_provider_response")
                frames = reader.readframes(reader.getnframes())
                total_frames += reader.getnframes()
                pcm_parts.append(frames)
        except (wave.Error, EOFError):
            raise ProviderError("invalid_provider_response") from None

    if params is None:
        raise ProviderError("invalid_provider_response")

    nchannels, sampwidth, framerate = params
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(nchannels)
        writer.setsampwidth(sampwidth)
        writer.setframerate(framerate)
        for part in pcm_parts:
            writer.writeframes(part)

    duration_ms = round((total_frames / framerate) * 1000)
    return buffer.getvalue(), duration_ms


class SarvamNarrator:
    """Synthesises approved translated text via Sarvam Bulbul POST /text-to-speech.

    Returns normalised audio metadata and bytes ready for Core's scoped staging writer.
    Never replaces the translation step.
    """

    def __init__(
        self,
        transport: Transport,
        *,
        model: str | None = None,
        output_audio_codec: str = DEFAULT_CODEC,
    ) -> None:
        selected_model = (model or os.environ.get("SARVAM_TTS_MODEL") or "").strip()
        if not selected_model:
            selected_model = DEFAULT_TTS_MODEL
        if selected_model not in SUPPORTED_TTS_MODELS:
            raise ProviderError("invalid_request")
        codec = output_audio_codec.strip().lower()
        if codec not in _CODEC_MIME_TYPES:
            raise ProviderError("unsupported_media")
        self.transport = transport
        self.model = selected_model
        self.output_audio_codec = codec
        self.mime = _CODEC_MIME_TYPES[codec]

    def narrate(self, text: str, language: str, voice: str) -> dict:
        """Generate narration audio for approved text in a verified language and voice."""
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("invalid_request")
        if len(text) > MAX_TTS_CHARS:
            raise ProviderError("invalid_request")

        language_code = resolve_tts_language(language)
        speaker = validate_voice(voice, self.model)

        payload: dict[str, object] = {
            "text": text,
            "language_code": language_code,
            "speaker": speaker,
            "model": self.model,
        }
        if self.output_audio_codec != DEFAULT_CODEC:
            payload["output_audio_codec"] = self.output_audio_codec

        data = self.transport.post(TTS_PATH, json=payload)
        if not isinstance(data, dict):
            raise ProviderError("invalid_provider_response")

        chunks = _decode_audio_chunks(data.get("audios"))
        warnings: list[str] = []
        duration_ms: int | None

        if self.output_audio_codec == "wav":
            audio_bytes, duration_ms = _assemble_wav_chunks(chunks)
        else:
            audio_bytes = b"".join(chunks)
            duration_ms = None
            warnings.append("duration_unavailable")

        request_id = data.get("request_id")
        logger.info(
            "sarvam.tts language=%s model=%s codec=%s chunks=%d bytes=%d duration_ms=%s "
            "request_id=%s",
            language_code,
            self.model,
            self.output_audio_codec,
            len(chunks),
            len(audio_bytes),
            duration_ms if duration_ms is not None else "unknown",
            request_id if isinstance(request_id, str) else "unknown",
        )

        return {
            "audio_bytes": audio_bytes,
            "mime": self.mime,
            "size_bytes": len(audio_bytes),
            "sha256": hashlib.sha256(audio_bytes).hexdigest(),
            "duration_ms": duration_ms,
            "language": language_code,
            "voice": speaker,
            "model": self.model,
            "request_id": request_id if isinstance(request_id, str) else None,
            "chunk_count": len(chunks),
            "warnings": warnings,
        }
