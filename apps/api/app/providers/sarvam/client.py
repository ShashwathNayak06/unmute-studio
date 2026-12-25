"""Transport only. Operation paths and payloads belong to adapter owners."""

import logging
import time
from typing import BinaryIO, Protocol

import httpx
from app.core.config import settings
from pydantic import SecretStr


class ProviderError(Exception):
    def __init__(self, code: str, retryable: bool = False):
        self.code = code
        self.retryable = retryable
        super().__init__(code)


class Transport(Protocol):
    def post(self, path: str, **payload) -> dict: ...


class SarvamClient:
    def __init__(
        self,
        key: SecretStr | None = settings.sarvam_api_key,
        transport: httpx.BaseTransport | None = None,
    ):
        if not key or not key.get_secret_value().strip():
            raise ProviderError("provider_unconfigured")
        self.http = httpx.Client(
            base_url="https://api.sarvam.ai",
            headers={"api-subscription-key": key.get_secret_value()},
            timeout=httpx.Timeout(30, connect=4),
            transport=transport,
            follow_redirects=False,
        )

    def close(self):
        self.http.close()

    def post(self, path: str, **payload) -> dict:
        if (
            not path.startswith("/")
            or path.startswith("//")
            or any(x in path for x in ("?", "#", "..", "\\"))
            or not payload.keys() <= {"json", "files", "data"}
        ):
            raise ProviderError("invalid_request")
        for attempt in range(2):
            try:
                response = self.http.post(path, **payload)
            except httpx.ConnectTimeout, httpx.ConnectError:
                if attempt == 0:
                    time.sleep(0.25)
                    continue
                raise ProviderError("provider_connection", True) from None
            except httpx.TimeoutException:
                raise ProviderError("provider_timeout") from None
            except httpx.HTTPError:
                raise ProviderError("provider_transport") from None
            logging.getLogger(__name__).info(
                "sarvam status=%d attempt=%d", response.status_code, attempt + 1
            )
            if response.status_code == 429:
                raise ProviderError("provider_throttled", True)
            if not response.is_success:
                raise ProviderError(
                    "provider_rejected" if response.status_code < 500 else "provider_unavailable"
                )
            try:
                data = response.json()
            except ValueError:
                raise ProviderError("invalid_provider_response") from None
            if not isinstance(data, dict):
                raise ProviderError("invalid_provider_response")
            return data
        raise ProviderError("provider_connection")


# Adapter boundaries only. Each feature owner validates the corresponding reply.


class SpeechToText(Protocol):
    def transcribe(self, speech: BinaryIO, mime: str, language: str | None = None) -> dict: ...


class LanguageModel(Protocol):
    def compose(self, task: str, context: dict) -> dict: ...


class Translation(Protocol):
    def localise(self, segments: list[str], source: str, target: str) -> list[str]: ...


class Narration(Protocol):
    def narrate(self, text: str, language: str, voice: str) -> dict: ...
