"""Bounded audio cross-correlation for separate performance tracks."""

from __future__ import annotations

import array
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.media.probe import ProbeError, probe_file

_RATE = 200
_WINDOW_SECONDS = 5
_MAX_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class Match:
    offset_ms: int
    score: float
    peak_ratio: float

    @property
    def reliable(self) -> bool:
        return self.score >= 0.38 and self.peak_ratio >= 1.12


@dataclass(frozen=True)
class SyncResult:
    suggested_offset_ms: int | None
    confidence: str
    start_match: Match | None
    end_match: Match | None
    drift_ms: int | None
    warnings: tuple[str, ...]
    manual_offset_ms: int | None
    applied_offset_ms: int | None


class SyncError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _decode(path: Path, timeout_seconds: float) -> array.array:
    try:
        info = probe_file(path, max_bytes=_MAX_BYTES, max_duration_seconds=3600)
    except ProbeError as exc:
        raise SyncError(exc.code) from None
    if not info.has_audio:
        raise SyncError("sync_audio_missing")
    try:
        process = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-t",
                "3600",
                "-i",
                str(path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(_RATE),
                "-f",
                "s16le",
                "pipe:1",
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
        )
    except FileNotFoundError:
        raise SyncError("ffmpeg_unavailable") from None
    except subprocess.TimeoutExpired:
        raise SyncError("sync_timeout") from None
    except OSError:
        raise SyncError("sync_decode_failed") from None
    if process.returncode != 0 or not process.stdout or len(process.stdout) % 2:
        raise SyncError("sync_decode_failed")
    values = array.array("h")
    values.frombytes(process.stdout)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def _correlation(
    reference: array.array, external: array.array, ref_start: int, max_lag: int
) -> Match | None:
    count = min(_WINDOW_SECONDS * _RATE, len(reference) - ref_start)
    if count < _RATE * 2:
        return None
    ref = reference[ref_start : ref_start + count]
    ref_mean = sum(ref) / count
    ref_centered = [value - ref_mean for value in ref]
    ref_energy = sum(value * value for value in ref_centered)
    if ref_energy <= 1e-9:
        return None
    candidates: list[tuple[float, int]] = []
    for lag in range(-max_lag, max_lag + 1):
        ext_start = ref_start + lag
        left = max(0, -ext_start)
        right = min(count, len(external) - ext_start)
        if right - left < _RATE * 2:
            continue
        other = external[ext_start + left : ext_start + right]
        size = len(other)
        mean = sum(other) / size
        energy = 0.0
        dot = 0.0
        for position, sample in enumerate(other, start=left):
            centered = sample - mean
            energy += centered * centered
            dot += ref_centered[position] * centered
        if energy > 1e-9:
            candidates.append((dot / math.sqrt(ref_energy * energy), lag))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    best_score, best_lag = candidates[0]
    second_score = next(
        (score for score, lag in candidates[1:] if abs(lag - best_lag) > _RATE // 10), 0.0
    )
    ratio = (best_score + 1.001) / (second_score + 1.001)
    return Match(round(best_lag * 1000 / _RATE), best_score, ratio)


def align_audio(
    reference_video: str | Path,
    external_audio: str | Path,
    *,
    manual_offset_ms: int | None = None,
    max_offset_ms: int = 30_000,
    frame_rate: float | None = None,
    timeout_seconds: float = 90,
) -> SyncResult:
    """Estimate `external audio time - video audio time`; positive delays external audio."""
    if (
        isinstance(max_offset_ms, bool)
        or not isinstance(max_offset_ms, int)
        or not 0 <= max_offset_ms <= 120_000
    ):
        raise SyncError("sync_limits_invalid")
    if manual_offset_ms is not None and (
        isinstance(manual_offset_ms, bool)
        or not isinstance(manual_offset_ms, int)
        or not -120_000 <= manual_offset_ms <= 120_000
    ):
        raise SyncError("sync_manual_offset_invalid")
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or not 0 < timeout_seconds <= 600
    ):
        raise SyncError("sync_limits_invalid")
    if frame_rate is not None and (
        isinstance(frame_rate, bool)
        or not isinstance(frame_rate, (int, float))
        or not math.isfinite(frame_rate)
        or not 0 < frame_rate <= 1000
    ):
        raise SyncError("sync_frame_rate_invalid")
    ref_path, ext_path = Path(reference_video), Path(external_audio)
    try:
        if ref_path.resolve() == ext_path.resolve():
            raise SyncError("sync_sources_must_differ")
    except OSError:
        raise SyncError("sync_source_missing") from None
    reference, external = _decode(ref_path, timeout_seconds), _decode(ext_path, timeout_seconds)
    ref_seconds = len(reference) / _RATE
    if ref_seconds < 4 or len(external) < _RATE * 2:
        raise SyncError("sync_media_too_short")
    max_lag = round(max_offset_ms * _RATE / 1000)
    start_at = min(2 * _RATE, max(0, len(reference) - _WINDOW_SECONDS * _RATE))
    end_at = max(0, len(reference) - (_WINDOW_SECONDS + 2) * _RATE)
    start_match = _correlation(reference, external, start_at, max_lag)
    end_match = (
        _correlation(reference, external, end_at, max_lag) if end_at != start_at else start_match
    )
    warnings: list[str] = []
    if start_match is None or end_match is None:
        warnings.append("sync_signal_unusable")
        confidence = "low"
        suggested = None
        drift = None
    else:
        drift = end_match.offset_ms - start_match.offset_ms
        consistent = abs(drift) <= (
            round(1000 / frame_rate) if frame_rate and frame_rate > 0 else 50
        )
        reliable = start_match.reliable and end_match.reliable and consistent
        confidence = (
            "high"
            if reliable and min(start_match.score, end_match.score) >= 0.6
            else "medium"
            if reliable
            else "low"
        )
        suggested = round((start_match.offset_ms + end_match.offset_ms) / 2)
        if not start_match.reliable or not end_match.reliable:
            warnings.append("sync_match_weak")
        if not consistent:
            warnings.append("sync_drift_detected")
        if suggested < -max_offset_ms or suggested > max_offset_ms:
            warnings.append("sync_outside_search_limit")
            confidence = "low"
    applied = (
        manual_offset_ms
        if manual_offset_ms is not None
        else suggested
        if confidence != "low"
        else None
    )
    if manual_offset_ms is not None:
        warnings.append("manual_offset_applied")
    elif applied is None:
        warnings.append("manual_review_required")
    return SyncResult(
        suggested,
        confidence,
        start_match,
        end_match,
        drift,
        tuple(dict.fromkeys(warnings)),
        manual_offset_ms,
        applied,
    )
