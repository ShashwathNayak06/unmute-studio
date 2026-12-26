"""Offline unit tests for Sachit's Sarvam Translate and Bulbul TTS adapters."""

import base64
import hashlib
import io
import json
import logging
import wave

import httpx
import pytest
from app.providers.sarvam.client import ProviderError, SarvamClient
from app.providers.sarvam.translate import SarvamTranslator
from app.providers.sarvam.tts import SarvamNarrator
from pydantic import SecretStr


def _make_wav_bytes(
    *, frames: int = 2400, framerate: int = 24000, channels: int = 1, sampwidth: int = 2
) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(b"\x00" * (frames * channels * sampwidth))
    return buf.getvalue()


class _FakeTransport:
    def __init__(self, handler):
        self.handler = handler
        self.calls: list[tuple[str, dict]] = []

    def post(self, path: str, **payload) -> dict:
        self.calls.append((path, payload))
        return self.handler(path, payload)


# ---------------------------------------------------------------------------
# SarvamTranslator tests
# ---------------------------------------------------------------------------


def test_translate_preserves_order_and_uses_verified_contract(caplog):
    responses = {
        "Hello Asha": "नमस्ते आशा",
        "Line 2 of 5": "5 में से पंक्ति 2",
    }

    def mock_http(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.sarvam.ai"
        assert request.url.path == "/translate"
        assert request.headers["api-subscription-key"] == "secret-fixture-key"
        body = json.loads(request.content)
        assert body["source_language_code"] == "en-IN"
        assert body["target_language_code"] == "hi-IN"
        assert body["model"] == "sarvam-translate:v1"
        assert body["mode"] == "formal"
        return httpx.Response(
            200,
            json={
                "translated_text": responses[body["input"]],
                "source_language_code": "en-IN",
                "request_id": "req-translate-1",
            },
        )

    client = SarvamClient(SecretStr("secret-fixture-key"), httpx.MockTransport(mock_http))
    try:
        with caplog.at_level(logging.INFO):
            result = SarvamTranslator(client).localise(["Hello Asha", "Line 2 of 5"], "en", "hi")
    finally:
        client.close()

    assert result == ["नमस्ते आशा", "5 में से पंक्ति 2"]
    assert "secret-fixture-key" not in caplog.text
    assert "Hello Asha" not in caplog.text
    assert "नमस्ते आशा" not in caplog.text


def test_translate_maps_odia_iso_alias_and_skips_same_language():
    transport = _FakeTransport(
        lambda _p, payload: {
            "translated_text": "ନମସ୍କାର",
            "source_language_code": payload["json"]["source_language_code"],
        }
    )
    translator = SarvamTranslator(transport)

    assert translator.localise(["Hello"], "en-IN", "or") == ["ନମସ୍କାର"]
    assert transport.calls[0][1]["json"]["target_language_code"] == "od-IN"

    # Empty input and matching non-auto source/target do not call the provider.
    assert translator.localise([], "en-IN", "hi-IN") == []
    assert translator.localise(["Keep me"], "hi", "hi-IN") == ["Keep me"]
    assert len(transport.calls) == 1


def test_translate_mayura_allows_auto_and_enforces_limits():
    transport = _FakeTransport(
        lambda _p, _payload: {"translated_text": "Translated", "source_language_code": "hi-IN"}
    )
    mayura = SarvamTranslator(transport, model="mayura:v1", mode="code-mixed")
    assert mayura.localise(["Namaste"], "auto", "en-IN") == ["Translated"]

    # Auto detection is rejected on sarvam-translate:v1.
    sarvam_tr = SarvamTranslator(transport, model="sarvam-translate:v1")
    with pytest.raises(ProviderError, match="unsupported_language"):
        sarvam_tr.localise(["Namaste"], "auto", "en-IN")

    # Language outside mayura's 11 core languages is rejected.
    with pytest.raises(ProviderError, match="unsupported_language"):
        mayura.localise(["Hello"], "en-IN", "as-IN")

    # Model-specific char limits enforced.
    with pytest.raises(ProviderError, match="invalid_request"):
        mayura.localise(["a" * 1001], "en-IN", "hi-IN")
    with pytest.raises(ProviderError, match="invalid_request"):
        sarvam_tr.localise(["a" * 2001], "en-IN", "hi-IN")


@pytest.mark.parametrize(
    "segments,source,target,code",
    [
        (["   "], "en-IN", "hi-IN", "invalid_request"),
        (["ok", ""], "en-IN", "hi-IN", "invalid_request"),
        (["ok"], "xx-ZZ", "hi-IN", "unsupported_language"),
        (["ok"], "en-IN", "fr-FR", "unsupported_language"),
    ],
)
def test_translate_rejects_invalid_inputs(segments, source, target, code):
    transport = _FakeTransport(lambda _p, _payload: {"translated_text": "unused"})
    with pytest.raises(ProviderError, match=code):
        SarvamTranslator(transport).localise(segments, source, target)
    assert transport.calls == []


def test_translate_rejects_invalid_config_and_malformed_response():
    transport = _FakeTransport(lambda _p, _payload: {"translated_text": "   "})
    with pytest.raises(ProviderError, match="invalid_request"):
        SarvamTranslator(transport, model="unknown:v9")
    with pytest.raises(ProviderError, match="invalid_request"):
        SarvamTranslator(transport, model="sarvam-translate:v1", mode="code-mixed")
    with pytest.raises(ProviderError, match="invalid_provider_response"):
        SarvamTranslator(transport).localise(["Hello"], "en-IN", "hi-IN")


@pytest.mark.parametrize(
    "status,code",
    [(429, "provider_throttled"), (400, "provider_rejected"), (500, "provider_unavailable")],
)
def test_translate_propagates_provider_errors(status, code):
    def mock_http(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": "failed"})

    client = SarvamClient(SecretStr("fixture"), httpx.MockTransport(mock_http))
    try:
        with pytest.raises(ProviderError, match=code):
            SarvamTranslator(client).localise(["Hello"], "en-IN", "hi-IN")
    finally:
        client.close()


# ---------------------------------------------------------------------------
# SarvamNarrator tests
# ---------------------------------------------------------------------------


def test_tts_single_chunk_wav_returns_normalised_metadata(caplog):
    wav_bytes = _make_wav_bytes(frames=24000, framerate=24000)  # exactly 1000 ms

    def mock_http(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.sarvam.ai"
        assert request.url.path == "/text-to-speech"
        assert request.headers["api-subscription-key"] == "secret-tts-key"
        body = json.loads(request.content)
        assert body == {
            "text": "नमस्ते आशा",
            "language_code": "hi-IN",
            "speaker": "shubh",
            "model": "bulbul:v3",
        }
        return httpx.Response(
            200,
            json={
                "request_id": "req-tts-1",
                "audios": [base64.b64encode(wav_bytes).decode("ascii")],
            },
        )

    client = SarvamClient(SecretStr("secret-tts-key"), httpx.MockTransport(mock_http))
    try:
        with caplog.at_level(logging.INFO):
            result = SarvamNarrator(client).narrate("नमस्ते आशा", "hi", "Shubh")
    finally:
        client.close()

    assert result["mime"] == "audio/wav"
    assert result["language"] == "hi-IN"
    assert result["voice"] == "shubh"
    assert result["model"] == "bulbul:v3"
    assert result["duration_ms"] == 1000
    assert result["size_bytes"] == len(result["audio_bytes"])
    assert result["sha256"] == hashlib.sha256(result["audio_bytes"]).hexdigest()
    assert result["request_id"] == "req-tts-1"
    assert result["chunk_count"] == 1
    assert result["warnings"] == []
    assert "secret-tts-key" not in caplog.text
    assert "नमस्ते आशा" not in caplog.text


def test_tts_concatenates_multiple_wav_chunks_accurately():
    chunk_a = _make_wav_bytes(frames=12000, framerate=24000)  # 500 ms
    chunk_b = _make_wav_bytes(frames=18000, framerate=24000)  # 750 ms
    transport = _FakeTransport(
        lambda _p, _payload: {
            "audios": [
                base64.b64encode(chunk_a).decode("ascii"),
                base64.b64encode(chunk_b).decode("ascii"),
            ]
        }
    )
    result = SarvamNarrator(transport).narrate("Test", "or-IN", "ritu")
    assert result["language"] == "od-IN"
    assert result["chunk_count"] == 2
    assert result["duration_ms"] == 1250
    with wave.open(io.BytesIO(result["audio_bytes"]), "rb") as reader:
        assert reader.getnframes() == 30000


def test_tts_validates_voice_per_model_and_language():
    transport = _FakeTransport(lambda _p, _payload: {"audios": []})
    v3 = SarvamNarrator(transport, model="bulbul:v3")
    with pytest.raises(ProviderError, match="unsupported_voice"):
        v3.narrate("Hello", "hi-IN", "meera")
    with pytest.raises(ProviderError, match="unsupported_voice"):
        v3.narrate("Hello", "hi-IN", "simran_hi_narration")
    with pytest.raises(ProviderError, match="unsupported_language"):
        v3.narrate("Hello", "as-IN", "shubh")
    with pytest.raises(ProviderError, match="invalid_request"):
        v3.narrate("   ", "hi-IN", "shubh")
    with pytest.raises(ProviderError, match="invalid_request"):
        v3.narrate("a" * 2501, "hi-IN", "shubh")

    v4 = SarvamNarrator(transport, model="bulbul:v4-flash")
    with pytest.raises(ProviderError, match="unsupported_voice"):
        v4.narrate("Hello", "hi-IN", "shubh")
    assert transport.calls == []

    wav_bytes = _make_wav_bytes(frames=2400, framerate=24000)
    ok_transport = _FakeTransport(
        lambda _p, _payload: {"audios": [base64.b64encode(wav_bytes).decode("ascii")]}
    )
    result = SarvamNarrator(ok_transport, model="bulbul:v4-flash").narrate(
        "Hello", "hi-IN", "simran_hi_narration"
    )
    assert result["voice"] == "simran_hi_narration"
    assert result["duration_ms"] == 100


def test_tts_mp3_codec_warns_when_duration_unavailable():
    fake_mp3 = b"ID3fixture-audio"
    transport = _FakeTransport(
        lambda _p, _payload: {"audios": [base64.b64encode(fake_mp3).decode("ascii")]}
    )
    narrator = SarvamNarrator(transport, output_audio_codec="mp3")
    result = narrator.narrate("Hello", "en-IN", "shubh")
    assert result["mime"] == "audio/mpeg"
    assert result["audio_bytes"] == fake_mp3
    assert result["duration_ms"] is None
    assert result["warnings"] == ["duration_unavailable"]
    assert transport.calls[0][1]["json"]["output_audio_codec"] == "mp3"

    with pytest.raises(ProviderError, match="unsupported_media"):
        SarvamNarrator(transport, output_audio_codec="ogg")


@pytest.mark.parametrize(
    "response_body",
    [
        {},
        {"audios": []},
        {"audios": ["   "]},
        {"audios": ["not!valid!base64"]},
        {"audios": [base64.b64encode(b"not-a-wav").decode("ascii")]},
        {
            "audios": [
                base64.b64encode(_make_wav_bytes(framerate=24000)).decode("ascii"),
                base64.b64encode(_make_wav_bytes(framerate=16000)).decode("ascii"),
            ]
        },
    ],
)
def test_tts_rejects_malformed_provider_responses(response_body):
    transport = _FakeTransport(lambda _p, _payload: response_body)
    with pytest.raises(ProviderError, match="invalid_provider_response"):
        SarvamNarrator(transport).narrate("Hello", "hi-IN", "shubh")


@pytest.mark.parametrize(
    "status,code",
    [(429, "provider_throttled"), (400, "provider_rejected"), (500, "provider_unavailable")],
)
def test_tts_propagates_provider_errors(status, code):
    def mock_http(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": "failed"})

    client = SarvamClient(SecretStr("fixture"), httpx.MockTransport(mock_http))
    try:
        with pytest.raises(ProviderError, match=code):
            SarvamNarrator(client).narrate("Hello", "hi-IN", "shubh")
    finally:
        client.close()
