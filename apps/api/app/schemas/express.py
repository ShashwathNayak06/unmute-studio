"""Feature-local Sarvam configuration and language mapping."""

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import Settings
from app.providers.sarvam.client import ProviderError

_SPEECH_MODEL = "saaras:v4"
_CHAT_MODEL = "sarvam-105b"


class _ModelSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Settings.model_config["env_file"],
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )
    sarvam_stt_model: str = _SPEECH_MODEL
    sarvam_llm_model: str = _CHAT_MODEL


def speech_model() -> str:
    model = _ModelSettings().sarvam_stt_model
    if model != _SPEECH_MODEL:
        raise ProviderError("provider_unconfigured")
    return model


def chat_model() -> str:
    model = _ModelSettings().sarvam_llm_model
    if model != _CHAT_MODEL:
        raise ProviderError("provider_unconfigured")
    return model


# Sarvam uses od-IN for BCP-47 or-IN.
_CODES = {
    f"{code}-in": f"{code}-IN"
    for code in "as bn brx doi en gu hi kn kok ks mai ml mni mr ne or pa sa sat sd ta te ur".split()
}
_CODES["od-in"] = "or-IN"


def language_tag(value: str) -> str:
    if isinstance(value, str):
        code = value.strip().lower()
        if "-" not in code:
            code += "-in"
        if code in _CODES:
            return _CODES[code]
    raise ProviderError("unsupported_language")
