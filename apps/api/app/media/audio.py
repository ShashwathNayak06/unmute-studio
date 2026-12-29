"""Bounded FFmpeg based audio measurement and conservative enhancement."""

from __future__ import annotations

import array
import math
import statistics
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.media.probe import ProbeError, probe_file

_SAMPLE_RATE = 16_000
_WINDOW_SAMPLES = _SAMPLE_RATE // 10
_MAX_DURATION_SECONDS = 60 * 60
_MAX_SOURCE_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class SilenceInterval:
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class AudioAnalysis:
    duration_ms: int
    sample_rate_hz: int
    channels: int
    rms_dbfs: float
    peak_dbfs: float
    clipping_samples: int
    silence_intervals: tuple[SilenceInterval, ...]
    noise_floor_dbfs: float
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class EnhancementSettings:
    noise_reduction: float = 0.25
    hum_reduction: bool = False
    hum_frequency_hz: int = 50
    eq_preset: str = "neutral"
    compression: float = 0.2
    normalize_loudness: bool = True


@dataclass(frozen=True)
class EnhancementResult:
    output_path: Path
    before: AudioAnalysis
    after: AudioAnalysis
    warnings: tuple[str, ...]


class AudioError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _run(command: list[str], timeout_seconds: float) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
        )
    except FileNotFoundError:
        raise AudioError("ffmpeg_unavailable") from None
    except subprocess.TimeoutExpired:
        raise AudioError("audio_processing_timeout") from None
    except OSError:
        raise AudioError("audio_processing_failed") from None
    if result.returncode != 0:
        raise AudioError("audio_processing_failed")
    return result


def _decode_pcm(path: Path, timeout_seconds: float) -> array.array:
    try:
        info = probe_file(
            path, max_bytes=_MAX_SOURCE_BYTES, max_duration_seconds=_MAX_DURATION_SECONDS
        )
    except ProbeError as exc:
        raise AudioError(exc.code) from None
    if not info.has_audio:
        raise AudioError("audio_stream_missing")
    result = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-t",
            str(_MAX_DURATION_SECONDS),
            "-i",
            str(path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(_SAMPLE_RATE),
            "-f",
            "s16le",
            "pipe:1",
        ],
        timeout_seconds,
    )
    if not result.stdout or len(result.stdout) % 2:
        raise AudioError("audio_decode_invalid")
    values = array.array("h")
    values.frombytes(result.stdout)
    if values.itemsize != 2:
        raise AudioError("audio_decode_unsupported")
    if sys.byteorder != "little":
        values.byteswap()
    return values


def analyze_audio(path: str | Path, *, timeout_seconds: float = 45) -> AudioAnalysis:
    source = Path(path)
    samples = _decode_pcm(source, timeout_seconds)
    if not samples:
        raise AudioError("audio_decode_invalid")
    peaks: list[float] = []
    powers: list[float] = []
    silence: list[SilenceInterval] = []
    silent_start: int | None = None
    clipping = 0
    total_square = 0
    for start in range(0, len(samples), _WINDOW_SAMPLES):
        chunk = samples[start : start + _WINDOW_SAMPLES]
        if not chunk:
            continue
        peak = max(abs(value) for value in chunk) / 32768
        square = sum(value * value for value in chunk)
        rms = math.sqrt(square / len(chunk)) / 32768
        peaks.append(peak)
        powers.append(rms)
        total_square += square
        clipping += sum(1 for value in chunk if abs(value) >= 32700)
        block_start = round(start * 1000 / _SAMPLE_RATE)
        block_end = round((start + len(chunk)) * 1000 / _SAMPLE_RATE)
        if rms < 10 ** (-48 / 20):
            if silent_start is None:
                silent_start = block_start
        elif silent_start is not None:
            if block_start - silent_start >= 400:
                silence.append(SilenceInterval(silent_start, block_start))
            silent_start = None
        if (
            start + len(chunk) == len(samples)
            and silent_start is not None
            and block_end - silent_start >= 400
        ):
            silence.append(SilenceInterval(silent_start, block_end))
    rms_dbfs = 20 * math.log10(max(math.sqrt(total_square / len(samples)) / 32768, 1e-12))
    peak_dbfs = 20 * math.log10(max(max(peaks), 1e-12))
    noise_values = [20 * math.log10(max(value, 1e-12)) for value in powers]
    warnings = ("clipping_detected",) if clipping else ()
    return AudioAnalysis(
        duration_ms=round(len(samples) * 1000 / _SAMPLE_RATE),
        sample_rate_hz=_SAMPLE_RATE,
        channels=1,
        rms_dbfs=rms_dbfs,
        peak_dbfs=peak_dbfs,
        clipping_samples=clipping,
        silence_intervals=tuple(silence),
        noise_floor_dbfs=statistics.quantiles(noise_values, n=10)[0]
        if len(noise_values) >= 2
        else noise_values[0],
        warnings=warnings,
    )


def extract_wav(
    source_path: str | Path, output_path: str | Path, *, timeout_seconds: float = 90
) -> Path:
    """Decode the first real audio stream to bounded mono PCM WAV for STT."""
    source, output = Path(source_path), Path(output_path)
    created_output = False
    try:
        if (
            source.resolve() == output.resolve()
            or not source.is_file()
            or output.exists()
            or output.is_symlink()
        ):
            raise AudioError("audio_path_invalid")
        output.parent.mkdir(parents=True, exist_ok=True)
        created_output = True
        _run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-t",
                str(_MAX_DURATION_SECONDS),
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm,wav,mp3,ogg,aac,flac,avi,mpeg,mpegts,asf,flv,aiff,amr",
                "-i",
                str(source),
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(_SAMPLE_RATE),
                "-c:a",
                "pcm_s16le",
                "-map_metadata",
                "-1",
                str(output),
            ],
            timeout_seconds,
        )
        info = probe_file(
            output, max_bytes=_MAX_SOURCE_BYTES, max_duration_seconds=_MAX_DURATION_SECONDS
        )
        if not info.has_audio or not output.is_file() or output.stat().st_size <= 44:
            raise AudioError("audio_output_invalid")
        return output
    except Exception:
        if created_output:
            output.unlink(missing_ok=True)
        raise


def _validated_settings(settings: EnhancementSettings) -> None:
    if (
        isinstance(settings.noise_reduction, bool)
        or not isinstance(settings.noise_reduction, (int, float))
        or not math.isfinite(settings.noise_reduction)
        or not 0 <= settings.noise_reduction <= 1
        or isinstance(settings.compression, bool)
        or not isinstance(settings.compression, (int, float))
        or not math.isfinite(settings.compression)
        or not 0 <= settings.compression <= 1
    ):
        raise AudioError("enhancement_setting_invalid")
    if not isinstance(settings.hum_reduction, bool) or not isinstance(
        settings.normalize_loudness, bool
    ):
        raise AudioError("enhancement_setting_invalid")
    if settings.hum_frequency_hz not in {50, 60}:
        raise AudioError("enhancement_setting_invalid")
    if settings.eq_preset not in {"neutral", "vocal", "acoustic", "speech"}:
        raise AudioError("enhancement_setting_invalid")


def _filters(settings: EnhancementSettings) -> list[str]:
    _validated_settings(settings)
    filters: list[str] = []
    if settings.noise_reduction > 0:
        reduction_db = 4 + settings.noise_reduction * 8
        filters.append(f"afftdn=nr={reduction_db:.1f}:nf=-50:tn=1")
    if settings.hum_reduction:
        for harmonic in range(1, 5):
            filters.append(
                f"equalizer=f={settings.hum_frequency_hz * harmonic}:width_type=o:w=1:g=-8"
            )
    eq = {
        "neutral": (),
        "vocal": (
            "equalizer=f=140:width_type=q:w=1:g=1.2",
            "equalizer=f=3200:width_type=q:w=1:g=1.5",
        ),
        "acoustic": (
            "equalizer=f=110:width_type=q:w=1:g=0.8",
            "equalizer=f=6500:width_type=q:w=1:g=0.8",
        ),
        "speech": ("highpass=f=80", "equalizer=f=2800:width_type=q:w=1:g=1.5"),
    }
    filters.extend(eq[settings.eq_preset])
    if settings.compression > 0:
        ratio = 1.5 + settings.compression * 3
        filters.append(
            f"acompressor=threshold=-20dB:ratio={ratio:.2f}:attack=20:release=180:makeup=1"
        )
    if settings.normalize_loudness:
        filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    return filters


def enhance_audio(
    source_path: str | Path,
    output_path: str | Path,
    settings: EnhancementSettings,
    *,
    timeout_seconds: float = 300,
) -> EnhancementResult:
    """Create an independent PCM WAV; never writes to or replaces the source."""
    _validated_settings(settings)
    source, output = Path(source_path), Path(output_path)
    try:
        if (
            source.resolve() == output.resolve()
            or not source.is_file()
            or output.exists()
            or output.is_symlink()
        ):
            raise AudioError("audio_path_invalid")
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise AudioError("audio_path_invalid") from None
    before = analyze_audio(source, timeout_seconds=timeout_seconds)
    command = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-vn",
        "-map_metadata",
        "-1",
    ]
    filters = _filters(settings)
    if filters:
        command.extend(("-af", ",".join(filters)))
    command.extend(("-c:a", "pcm_s16le", "-ar", str(_SAMPLE_RATE), "-ac", "2", str(output)))
    created_output = True
    try:
        _run(command, timeout_seconds)
        if not output.is_file() or output.stat().st_size <= 44:
            raise AudioError("audio_output_invalid")
        after = analyze_audio(output, timeout_seconds=timeout_seconds)
        warnings = list(after.warnings)
        if after.clipping_samples > before.clipping_samples:
            warnings.append("new_clipping_detected")
        return EnhancementResult(output, before, after, tuple(dict.fromkeys(warnings)))
    except Exception:
        if created_output:
            output.unlink(missing_ok=True)
        raise
