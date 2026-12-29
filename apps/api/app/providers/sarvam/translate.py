"""Sarvam Translate adapter implementing the shared Translation protocol.

Owner: Sachit (Discover & Multilingual Content).
Verified against Sarvam AI REST API (POST /translate) and sarvamai 0.1.52 types.
"""

import logging
import os
from dataclasses import dataclass

from app.providers.sarvam.client import ProviderError, Transport

logger = logging.getLogger(__name__)

TRANSLATE_PATH = "/translate"
DEFAULT_TRANSLATE_MODEL = "sarvam-translate:v1"

# Core 11 languages supported by both mayura:v1 and sarvam-translate:v1.
MAYURA_LANGUAGES = frozenset(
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

# Full 23 languages supported by sarvam-translate:v1.
SARVAM_TRANSLATE_LANGUAGES = MAYURA_LANGUAGES | frozenset(
    {
        "as-IN",
        "brx-IN",
        "doi-IN",
        "kok-IN",
        "ks-IN",
        "mai-IN",
        "mni-IN",
        "ne-IN",
        "sa-IN",
        "sat-IN",
        "sd-IN",
        "ur-IN",
    }
)


@dataclass(frozen=True)
class _ModelSpec:
    max_chars: int
    languages: frozenset[str]
    supports_auto: bool
    modes: frozenset[str]


_MODEL_CONFIG: dict[str, _ModelSpec] = {
    "sarvam-translate:v1": _ModelSpec(
        max_chars=2000,
        languages=SARVAM_TRANSLATE_LANGUAGES,
        supports_auto=False,
        modes=frozenset({"formal"}),
    ),
    "mayura:v1": _ModelSpec(
        max_chars=1000,
        languages=MAYURA_LANGUAGES,
        supports_auto=True,
        modes=frozenset({"formal", "classic-colloquial", "modern-colloquial", "code-mixed"}),
    ),
}

# Explicit mapping from internal BCP-47 / ISO-639 tags to verified Sarvam tags.
# Note: ISO 639-1 uses "or" for Odia, whereas Sarvam expects "od-IN".
_LANGUAGE_ALIASES: dict[str, str] = {
    "auto": "auto",
    **{tag.lower(): tag for tag in SARVAM_TRANSLATE_LANGUAGES},
    **{tag.split("-")[0].lower(): tag for tag in SARVAM_TRANSLATE_LANGUAGES},
    "or": "od-IN",
    "or-in": "od-IN",
}


def resolve_translate_language(tag: str, *, allow_auto: bool, model: str) -> str:
    """Map an internal language tag to a verified Sarvam Translate language code."""
    if not isinstance(tag, str) or not tag.strip():
        raise ProviderError("unsupported_language")
    normalised = _LANGUAGE_ALIASES.get(tag.strip().lower())
    if normalised is None:
        raise ProviderError("unsupported_language")
    spec = _MODEL_CONFIG[model]
    if normalised == "auto":
        if not (allow_auto and spec.supports_auto):
            raise ProviderError("unsupported_language")
        return normalised
    if normalised not in spec.languages:
        raise ProviderError("unsupported_language")
    return normalised


class SarvamTranslator:
    """Translates ordered text segments via Sarvam POST /translate.

    Each segment is sent individually so internal segment IDs and ordering
    cannot be merged or dropped by delimiter rewriting.
    """

    def __init__(
        self,
        transport: Transport,
        *,
        model: str | None = None,
        mode: str = "formal",
    ) -> None:
        selected_model = (model or os.environ.get("SARVAM_TRANSLATE_MODEL") or "").strip()
        if not selected_model:
            selected_model = DEFAULT_TRANSLATE_MODEL
        spec = _MODEL_CONFIG.get(selected_model)
        if spec is None or mode not in spec.modes:
            raise ProviderError("invalid_request")
        self.transport = transport
        self.model = selected_model
        self.mode = mode
        self.max_chars = spec.max_chars

    def localise(self, segments: list[str], source: str, target: str) -> list[str]:
        """Translate ordered segments from source language to target language."""
        if not isinstance(segments, list):
            raise ProviderError("invalid_request")
        source_code = resolve_translate_language(source, allow_auto=True, model=self.model)
        target_code = resolve_translate_language(target, allow_auto=False, model=self.model)

        if not segments:
            return []

        for segment in segments:
            if not isinstance(segment, str) or not segment.strip():
                raise ProviderError("invalid_request")
            if len(segment) > self.max_chars:
                raise ProviderError("invalid_request")

        if source_code != "auto" and source_code == target_code:
            return list(segments)

        translated: list[str] = []
        for index, segment in enumerate(segments):
            payload = {
                "input": segment,
                "source_language_code": source_code,
                "target_language_code": target_code,
                "model": self.model,
                "mode": self.mode,
            }
            data = self.transport.post(TRANSLATE_PATH, json=payload)
            if not isinstance(data, dict):
                raise ProviderError("invalid_provider_response")
            text = data.get("translated_text")
            if not isinstance(text, str) or not text.strip():
                raise ProviderError("invalid_provider_response")
            request_id = data.get("request_id")
            logger.info(
                "sarvam.translate segment=%d/%d source=%s target=%s model=%s request_id=%s",
                index + 1,
                len(segments),
                source_code,
                target_code,
                self.model,
                request_id if isinstance(request_id, str) else "unknown",
            )
            translated.append(text)

        return translated
