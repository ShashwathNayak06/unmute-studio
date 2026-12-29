"""Fixed-argument FFmpeg performance renderer and full-output validation."""

from __future__ import annotations

import hashlib
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.media.captions import Cue, to_webvtt
from app.media.probe import ProbeError, ProbeInfo, probe_file

_RATIOS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "16:9": (1920, 1080)}
_MAX_INPUTS = 8
_MAX_BYTES = 512 * 1024 * 1024
_MAX_DURATION_SECONDS = 3600


@dataclass(frozen=True)
class RenderRequest:
    video_paths: tuple[Path, ...]
    audio_paths: tuple[Path, ...]
    output_path: Path
    aspect_ratio: str = "9:16"
    start_ms: int = 0
    end_ms: int | None = None
    offset_ms: int = 0
    captions: tuple[Cue, ...] = ()


@dataclass(frozen=True)
class RenderResult:
    output_path: Path
    probe: ProbeInfo
    sha256: str
    warnings: tuple[str, ...]


class RenderError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _run(
    command: list[str], timeout_seconds: float, *, cwd: str | Path | None = None, checkpoint=None
) -> subprocess.CompletedProcess:
    try:
        if checkpoint:
            import time

            from app.media.faceless import run

            with tempfile.TemporaryDirectory() as tmp:
                run(
                    Path(cwd or tmp),
                    command,
                    lambda _: checkpoint(),
                    70,
                    time.monotonic() + timeout_seconds,
                )
            return subprocess.CompletedProcess(command, 0)
        result = subprocess.run(
            command, check=False, capture_output=True, timeout=timeout_seconds, cwd=cwd
        )
    except FileNotFoundError:
        raise RenderError("ffmpeg_unavailable") from None
    except subprocess.TimeoutExpired:
        raise RenderError("render_timeout") from None
    except OSError:
        raise RenderError("render_failed") from None
    if result.returncode != 0:
        raise RenderError("render_failed")
    return result


def _srt(cues: tuple[Cue, ...], duration_ms: int) -> str:
    webvtt = to_webvtt(cues, duration_ms)
    lines = webvtt.splitlines()[2:]
    blocks: list[str] = []
    index = 1
    cursor = 0
    while cursor < len(lines):
        if not lines[cursor].strip():
            cursor += 1
            continue
        timestamp = lines[cursor + 1].replace(".", ",")
        text = lines[cursor + 2]
        blocks.append(f"{index}\n{timestamp}\n{text}\n")
        index += 1
        cursor += 3
    return "\n".join(blocks)


def _source_probe(path: Path, require: str) -> ProbeInfo:
    try:
        info = probe_file(path, max_bytes=_MAX_BYTES, max_duration_seconds=_MAX_DURATION_SECONDS)
    except ProbeError as exc:
        raise RenderError(exc.code) from None
    if require == "video" and not info.has_video:
        raise RenderError("video_stream_missing")
    if require == "audio" and not info.has_audio:
        raise RenderError("audio_stream_missing")
    return info


def render_performance(
    request: RenderRequest, *, timeout_seconds: float = 900, checkpoint=None
) -> RenderResult:
    """Render to a new path; inputs remain immutable and output is fully decoded before return."""
    if request.aspect_ratio not in _RATIOS:
        raise RenderError("aspect_ratio_invalid")
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not math.isfinite(timeout_seconds)
        or not 0 < timeout_seconds <= 3600
    ):
        raise RenderError("render_limits_invalid")
    if not request.video_paths and not request.audio_paths:
        raise RenderError("render_source_missing")
    if len(request.video_paths) + len(request.audio_paths) > _MAX_INPUTS:
        raise RenderError("render_input_limit")
    if (
        isinstance(request.start_ms, bool)
        or not isinstance(request.start_ms, int)
        or request.start_ms < 0
        or (
            request.end_ms is not None
            and (
                isinstance(request.end_ms, bool)
                or not isinstance(request.end_ms, int)
                or request.end_ms <= request.start_ms
            )
        )
    ):
        raise RenderError("trim_range_invalid")
    if (
        isinstance(request.offset_ms, bool)
        or not isinstance(request.offset_ms, int)
        or abs(request.offset_ms) > 120_000
    ):
        raise RenderError("sync_manual_offset_invalid")
    width, height = _RATIOS[request.aspect_ratio]
    out = Path(request.output_path)
    sources = tuple(Path(path) for path in (*request.video_paths, *request.audio_paths))
    try:
        if out.exists() or out.is_symlink():
            raise RenderError("render_output_exists")
        out.parent.mkdir(parents=True, exist_ok=True)
        resolved_output = out.resolve()
        if any(path.resolve() == resolved_output for path in sources):
            raise RenderError("render_output_matches_source")
    except OSError:
        raise RenderError("render_path_invalid") from None
    video_info = [_source_probe(path, "video") for path in request.video_paths]
    audio_info = [_source_probe(path, "audio") for path in request.audio_paths]
    video_duration = sum(item.duration_seconds for item in video_info) if video_info else None
    audio_duration = min((item.duration_seconds for item in audio_info), default=None)
    duration = min(value for value in (video_duration, audio_duration) if value is not None)
    start = request.start_ms / 1000
    end = request.end_ms / 1000 if request.end_ms is not None else duration
    if start >= duration or end > duration or end <= start:
        raise RenderError("trim_range_out_of_bounds")
    rendered_duration = end - start
    if request.captions:
        try:
            to_webvtt(request.captions, round(rendered_duration * 1000))
        except ValueError as exc:
            raise RenderError(getattr(exc, "code", "caption_invalid")) from exc
    if len(request.video_paths) > 1 and not request.audio_paths:
        raise RenderError("multi_clip_requires_audio_track")

    with tempfile.TemporaryDirectory(prefix="unmute-perform-") as scratch_dir:
        subtitle_path: Path | None = None
        if request.captions:
            subtitle_path = Path(scratch_dir) / "captions.srt"
            subtitle_path.write_text(
                _srt(request.captions, round(rendered_duration * 1000)), encoding="utf-8"
            )
        input_paths = [*request.video_paths, *request.audio_paths]
        command = [
            "ffmpeg",
            "-cpucount",
            "2",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-filter_complex_threads",
            "2",
        ]
        if not request.video_paths:
            command.extend(
                ("-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r=30:d={duration:.3f}")
            )
            video_input_count = 0
        else:
            video_input_count = len(request.video_paths)
        for path in input_paths:
            command.extend(("-i", str(path)))
        graph: list[str] = []
        video_labels: list[str] = []
        for index in range(video_input_count):
            label = f"v{index}"
            graph.append(
                f"[{index}:v:0]fps=30,scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1,setpts=PTS-STARTPTS[{label}]"
            )
            video_labels.append(f"[{label}]")
        if not video_input_count:
            graph.append(f"[0:v]trim=duration={rendered_duration:.3f},setpts=PTS-STARTPTS[v0]")
            video_labels.append("[v0]")
        if len(video_labels) > 1:
            graph.append("".join(video_labels) + f"concat=n={len(video_labels)}:v=1:a=0[vconcat]")
            video_label = "vconcat"
        else:
            video_label = video_labels[0][1:-1]
        graph.append(
            f"[{video_label}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[vtrim]"
        )
        video_label = "vtrim"
        if subtitle_path:
            graph.append(f"[{video_label}]subtitles=filename='captions.srt'[vout]")
            video_label = "vout"

        audio_labels: list[str] = []
        first_audio_input = video_input_count if request.video_paths else 1
        for index in range(len(request.audio_paths)):
            input_index = first_audio_input + index
            label = f"a{index}"
            filters = [f"atrim=start={start:.3f}:end={end:.3f}", "asetpts=PTS-STARTPTS"]
            if index == 0 and request.offset_ms > 0:
                filters.append(f"adelay={request.offset_ms}:all=1")
            elif index == 0 and request.offset_ms < 0:
                filters.extend(
                    (
                        f"atrim=start={abs(request.offset_ms) / 1000:.3f}",
                        "asetpts=PTS-STARTPTS",
                        f"apad=pad_dur={abs(request.offset_ms) / 1000:.3f}",
                    )
                )
            graph.append(f"[{input_index}:a:0]{','.join(filters)}[{label}]")
            audio_labels.append(f"[{label}]")
        if audio_labels:
            if len(audio_labels) > 1:
                graph.append(
                    "".join(audio_labels)
                    + f"amix=inputs={len(audio_labels)}:duration=longest:normalize=0[aout]"
                )
            else:
                graph.append(f"{audio_labels[0]}anull[aout]")
            audio_label = "aout"
        elif request.video_paths and video_info[0].has_audio:
            source_index = 0
            audio_filters = [f"atrim=start={start:.3f}:end={end:.3f}", "asetpts=PTS-STARTPTS"]
            if request.offset_ms > 0:
                audio_filters.append(f"adelay={request.offset_ms}:all=1")
            elif request.offset_ms < 0:
                audio_filters.extend(
                    (
                        f"atrim=start={abs(request.offset_ms) / 1000:.3f}",
                        "asetpts=PTS-STARTPTS",
                        f"apad=pad_dur={abs(request.offset_ms) / 1000:.3f}",
                    )
                )
            graph.append(f"[{source_index}:a:0]{','.join(audio_filters)}[aout]")
            audio_label = "aout"
        else:
            raise RenderError("audio_stream_missing")
        command.extend(
            (
                "-filter_complex",
                ";".join(graph),
                "-map",
                f"[{video_label}]",
                "-map",
                f"[{audio_label}]",
            )
        )
        command.extend(
            (
                "-t",
                f"{rendered_duration:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-threads",
                "3",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-map_metadata",
                "-1",
                "-movflags",
                "+faststart",
                str(out),
            )
        )
        try:
            _run(command, timeout_seconds, cwd=scratch_dir, checkpoint=checkpoint)
            if not out.is_file() or out.stat().st_size <= 1024:
                raise RenderError("render_output_invalid")
            _run(
                ["ffmpeg", "-nostdin", "-v", "error", "-i", str(out), "-f", "null", "-"],
                timeout_seconds,
                checkpoint=checkpoint,
            )
            result_probe = probe_file(
                out,
                max_bytes=4 * 1024 * 1024 * 1024,
                max_duration_seconds=_MAX_DURATION_SECONDS,
                max_frame_pixels=width * height,
            )
            if not result_probe.has_video or not result_probe.has_audio:
                raise RenderError("render_stream_validation_failed")
            video = next(stream for stream in result_probe.streams if stream.kind == "video")
            if video.width != width or video.height != height:
                raise RenderError("render_dimensions_invalid")
            if abs(result_probe.duration_seconds - rendered_duration) > max(
                1.0, rendered_duration * 0.03
            ):
                raise RenderError("render_duration_invalid")
            digest = hashlib.sha256()
            with out.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            warnings = ("audio_only_black_background",) if not request.video_paths else ()
            return RenderResult(out, result_probe, digest.hexdigest(), warnings)
        except Exception:
            out.unlink(missing_ok=True)
            raise
