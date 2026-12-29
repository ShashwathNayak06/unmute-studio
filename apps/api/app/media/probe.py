"""Bounded FFprobe inspection for server-owned Perform scratch files."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StreamInfo:
    index: int
    kind: str
    codec: str
    duration_seconds: float | None
    time_base: str | None
    sample_rate_hz: int | None = None
    channels: int | None = None
    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None
    rotation_degrees: int = 0


@dataclass(frozen=True)
class ProbeInfo:
    container: str
    duration_seconds: float
    streams: tuple[StreamInfo, ...]
    has_audio: bool
    has_video: bool


class ProbeError(ValueError):
    """Stable media error code. Never includes an input path or FFprobe output."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except TypeError, ValueError, OverflowError:
        return None
    return result if math.isfinite(result) and result >= 0 else None


def _integer(value: Any, *, minimum: int = 0, maximum: int = 2**31 - 1) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    if isinstance(value, str) and not value.isdecimal():
        return None
    try:
        result = int(value)
    except TypeError, ValueError, OverflowError:
        return None
    return result if minimum <= result <= maximum else None


def _rate(value: Any) -> float | None:
    if not isinstance(value, (str, int, float)):
        return None
    raw = str(value)
    try:
        numerator, denominator = raw.split("/", 1) if "/" in raw else (raw, "1")
        top, bottom = float(numerator), float(denominator)
    except TypeError, ValueError, OverflowError:
        return None
    if not math.isfinite(top) or not math.isfinite(bottom) or top < 0 or bottom <= 0:
        return None
    rate = top / bottom
    return rate if math.isfinite(rate) else None


def _rotation(stream: dict[str, Any]) -> int:
    raw: Any = (stream.get("tags") or {}).get("rotate")
    side_data = stream.get("side_data_list") or []
    for entry in side_data:
        if isinstance(entry, dict) and "rotation" in entry:
            raw = entry["rotation"]
            break
    try:
        value = int(round(float(raw or 0)))
    except TypeError, ValueError, OverflowError:
        return 0
    return value % 360 if value % 90 == 0 else 0


def probe_file(
    media_path: str | Path,
    *,
    max_bytes: int = 512 * 1024 * 1024,
    max_duration_seconds: float = 60 * 60,
    max_frame_pixels: int = 3840 * 2160,
    max_streams: int = 32,
    timeout_seconds: float = 12,
) -> ProbeInfo:
    """Inspect one regular scratch file with fixed FFprobe flags and strict bounds."""
    if (
        isinstance(max_bytes, bool)
        or not isinstance(max_bytes, int)
        or max_bytes <= 0
        or isinstance(max_streams, bool)
        or not isinstance(max_streams, int)
        or max_streams < 1
        or isinstance(max_frame_pixels, bool)
        or not isinstance(max_frame_pixels, int)
        or max_frame_pixels < 1
        or isinstance(max_duration_seconds, bool)
        or not isinstance(max_duration_seconds, (int, float))
        or not math.isfinite(max_duration_seconds)
        or max_duration_seconds <= 0
        or isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or not 0 < timeout_seconds <= 120
    ):
        raise ProbeError("media_limits_invalid")
    try:
        path = Path(media_path)
        if not path.is_file() or path.is_symlink():
            raise ProbeError("media_missing")
        size = path.stat().st_size
    except OSError, ValueError, TypeError:
        raise ProbeError("media_missing") from None
    if size <= 0:
        raise ProbeError("media_empty")
    if size > max_bytes:
        raise ProbeError("media_too_large")
    try:
        completed = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm,wav,mp3,ogg,aac,flac,avi,mpeg,mpegts,asf,flv,aiff,amr",
                "-max_alloc",
                str(64 * 1024 * 1024),
                "-show_entries",
                "format=format_name,duration:stream=index,codec_type,codec_name,duration,time_base,sample_rate,channels,width,height,avg_frame_rate,r_frame_rate:stream_tags=rotate:stream_side_data=rotation",
                "-of",
                "json",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
    except FileNotFoundError:
        raise ProbeError("ffprobe_unavailable") from None
    except subprocess.TimeoutExpired:
        raise ProbeError("media_probe_timeout") from None
    except OSError:
        raise ProbeError("media_probe_failed") from None
    if completed.returncode != 0:
        raise ProbeError("media_corrupt_or_unsupported")
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError, TypeError:
        raise ProbeError("media_probe_invalid") from None
    if not isinstance(result, dict):
        raise ProbeError("media_probe_invalid")
    raw_streams = result.get("streams")
    fmt = result.get("format")
    if not isinstance(raw_streams, list) or not isinstance(fmt, dict):
        raise ProbeError("media_corrupt_or_unsupported")
    if len(raw_streams) > max_streams:
        raise ProbeError("media_stream_limit")
    duration = _finite_number(fmt.get("duration"))
    if duration is None or duration <= 0:
        raise ProbeError("media_duration_invalid")
    if duration > max_duration_seconds:
        raise ProbeError("media_duration_limit")

    streams: list[StreamInfo] = []
    for raw in raw_streams:
        if not isinstance(raw, dict):
            raise ProbeError("media_probe_invalid")
        kind = raw.get("codec_type")
        if kind not in {"audio", "video"}:
            continue
        index = _integer(raw.get("index"), maximum=1024)
        codec = raw.get("codec_name")
        if index is None or not isinstance(codec, str) or not codec or len(codec) > 64:
            raise ProbeError("media_stream_invalid")
        width = _integer(raw.get("width"), minimum=1, maximum=32768) if kind == "video" else None
        height = _integer(raw.get("height"), minimum=1, maximum=32768) if kind == "video" else None
        if kind == "video":
            if width is None or height is None:
                raise ProbeError("media_dimensions_invalid")
            if width * height > max_frame_pixels:
                raise ProbeError("media_pixel_limit")
        sample_rate = (
            _integer(raw.get("sample_rate"), minimum=1, maximum=768000) if kind == "audio" else None
        )
        channels = _integer(raw.get("channels"), minimum=1, maximum=64) if kind == "audio" else None
        if kind == "audio" and (sample_rate is None or channels is None):
            raise ProbeError("media_audio_stream_invalid")
        time_base = raw.get("time_base")
        if time_base is not None and (not isinstance(time_base, str) or len(time_base) > 32):
            raise ProbeError("media_stream_invalid")
        streams.append(
            StreamInfo(
                index=index,
                kind=kind,
                codec=codec,
                duration_seconds=_finite_number(raw.get("duration")),
                time_base=time_base,
                sample_rate_hz=sample_rate,
                channels=channels,
                width=width,
                height=height,
                frame_rate=_rate(raw.get("avg_frame_rate") or raw.get("r_frame_rate"))
                if kind == "video"
                else None,
                rotation_degrees=_rotation(raw) if kind == "video" else 0,
            )
        )
    if not streams:
        raise ProbeError("media_no_audio_or_video")
    container = fmt.get("format_name")
    if not isinstance(container, str) or not container or len(container) > 256:
        container = "unknown"
    return ProbeInfo(
        container=container,
        duration_seconds=duration,
        streams=tuple(streams),
        has_audio=any(stream.kind == "audio" for stream in streams),
        has_video=any(stream.kind == "video" for stream in streams),
    )
