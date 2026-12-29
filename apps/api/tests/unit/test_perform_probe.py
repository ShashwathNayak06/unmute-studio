import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.media.probe import ProbeError, probe_file


@pytest.fixture
def media_file(tmp_path: Path) -> Path:
    target = tmp_path / "capture.bin"
    target.write_bytes(b"media bytes")
    return target


def test_probe_returns_video_rotation_and_audio_streams(monkeypatch, media_file):
    payload = {
        "format": {"format_name": "mov,mp4", "duration": "11.5"},
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "30/1",
                "time_base": "1/15360",
                "tags": {"rotate": "90"},
            },
            {
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
    }
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(payload)),
    )
    result = probe_file(media_file)
    assert result.has_video and result.has_audio
    assert result.streams[0].rotation_degrees == 90
    assert result.streams[1].sample_rate_hz == 48000


def test_probe_rejects_empty_file(tmp_path):
    target = tmp_path / "empty"
    target.touch()
    with pytest.raises(ProbeError, match="media_empty"):
        probe_file(target)


def test_probe_rejects_corrupt_payload(monkeypatch, media_file):
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=""),
    )
    with pytest.raises(ProbeError, match="media_corrupt_or_unsupported"):
        probe_file(media_file)


def test_probe_enforces_pixel_and_duration_limits(monkeypatch, media_file):
    payload = {
        "format": {"duration": "2"},
        "streams": [
            {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080}
        ],
    }
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(payload)),
    )
    with pytest.raises(ProbeError, match="media_pixel_limit"):
        probe_file(media_file, max_frame_pixels=1000)
    with pytest.raises(ProbeError, match="media_duration_limit"):
        probe_file(media_file, max_duration_seconds=1)


@pytest.mark.parametrize(
    "payload,code",
    [
        ("[]", "media_probe_invalid"),
        ('{"format": [], "streams": []}', "media_corrupt_or_unsupported"),
        ('{"format": {"duration": "NaN"}, "streams": []}', "media_duration_invalid"),
        ('{"format": {"duration": "2"}, "streams": [null]}', "media_probe_invalid"),
    ],
)
def test_probe_rejects_malformed_metadata(monkeypatch, media_file, payload, code):
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=payload),
    )
    with pytest.raises(ProbeError, match=code):
        probe_file(media_file)


def test_probe_limits_stream_count_and_bad_audio_metadata(monkeypatch, media_file):
    payload = {
        "format": {"duration": "2"},
        "streams": [
            {
                "index": 0,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
            {
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
    }
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(payload)),
    )
    with pytest.raises(ProbeError, match="media_stream_limit"):
        probe_file(media_file, max_streams=1)
    payload["streams"] = [{"index": 0, "codec_type": "audio", "codec_name": "aac"}]
    monkeypatch.setattr(
        "app.media.probe.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(payload)),
    )
    with pytest.raises(ProbeError, match="media_audio_stream_invalid"):
        probe_file(media_file)
