"""Fixed inputs, no shell, provider calls or network access."""

import json
import os
import signal
import subprocess
import time
import wave
from collections.abc import Callable
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import settings
from app.schemas.director import Cue, MediaRequest
from app.schemas.exports import Narration
from app.services.staging import wav_duration

SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
STYLES = {
    "minimal": ("161424", "AB97FF", 5),
    "story": ("24162F", "FFB999", 4),
    "lesson": ("082A34", "59EAD0", 5),
}
LIMIT = min(settings.max_upload_bytes, 32 * 1024**2)
TIMEOUT = min(150, settings.media_timeout_seconds)
SAMPLES = {
    "kn": (
        "ನನ್ನ ಕಥೆ",
        "ಇಂದು ಆರಂಭವಾಗುತ್ತದೆ.",
        650,
        2089,
        "99f685ba3086e1cb3955902ae5e2c0bad521398ddc4d4e406998d74855618d22",
    ),
    "en": (
        "Every story starts",
        "with one small step.",
        1147,
        2274,
        "c4358316f1741de97481f9b4d4985e2b9065e5082215661e18c72c3d0515b2b2",
    ),
    "hi": (
        "मेरी कहानी",
        "आज शुरू होती है।",
        804,
        1997,
        "383db95da1893df1ffd335f1475a50935fe73a1fa36136b59d4352b3a77e76db",
    ),
}
Tick = Callable[[int], None]


def sample(key: str, language: str) -> tuple[Narration, bytes]:
    first, last, split, end, digest = SAMPLES[key]
    if language.split("-")[0] != key:
        raise ValueError("language")
    audio = (Path(__file__).parent / "fixtures" / (key + ".wav")).read_bytes()
    if sha256(audio).hexdigest() != digest:
        raise ValueError("fixture integrity")
    cues = [
        Cue(start_ms=0, end_ms=split, text=first, language=language),
        Cue(start_ms=split, end_ms=end, text=last, language=language),
    ]
    return Narration(
        asset_id=None, fixture=key, language=language, captions=cues, duration_ms=end
    ), audio


def validate_cues(cues: list[Cue], text: str, language: str, duration: int) -> None:
    if (
        not 0 < len(cues) <= 120
        or not 500 <= duration <= min(60, settings.max_media_duration_seconds) * 1000
    ):
        raise ValueError("duration")
    previous = 0
    for c in cues:
        if (
            c.start_ms < previous
            or c.end_ms > duration
            or c.end_ms - c.start_ms < 400
            or c.language != language
            or not c.text.strip()
            or any(ord(x) < 32 or x in "{}\\" for x in c.text)
            or max(map(len, c.text.split())) > 21
        ):
            raise ValueError("caption")
        previous = c.end_ms
    if " ".join(" ".join(c.text.split()) for c in cues) != " ".join(text.split()):
        raise ValueError("script")


def check_audio(data: bytes) -> int:
    if len(data) > LIMIT:
        raise ValueError("audio size")
    duration = wav_duration(data)
    with wave.open(BytesIO(data), "rb") as wav:
        if (
            wav.getnchannels() not in (1, 2)
            or wav.getsampwidth() != 2
            or not 8000 <= wav.getframerate() <= 48000
        ):
            raise ValueError("audio format")
    return duration


def timestamp(ms: int) -> str:
    return f"0:{ms // 60000:02}:{ms // 1000 % 60:02}.{ms // 10 % 100:02}"


def subtitles(req: MediaRequest, fixture: bool) -> str:
    w, h = SIZES[req.ratio]
    _, _, align = STYLES[req.template_id]
    longest = max(len(word) for cue in req.captions for word in cue.text.split())
    size = min(68 if w == 1080 else 76, (w - 220) // longest)
    data = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Caption,Noto Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00110F10,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,{align},106,106,90,1
Style: Label,Noto Sans,32,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,3,0,1,0,0,8,40,40,{h // 7},1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    if fixture:
        data += "Dialogue: 1,0:00:00.00,0:01:00.00,Label,,0,0,0,,DEV FIXTURE  /  SYNTHETIC VOICE\n"
    for i, c in enumerate(req.captions, 1):
        label = f"{i:02}   /   " if req.template_id == "lesson" else ""
        data += f"Dialogue: 0,{timestamp(c.start_ms)},{timestamp(c.end_ms)},Caption,,0,0,0,,{{\\fad(70,60)}}{label}{c.text}\n"
    return data


def run(folder: Path, args: list[str], tick: Tick, stage: int, deadline: float) -> bytes:
    tick(stage)
    cmd = [
        "prlimit",
        "--as=3221225472",
        "--nofile=128",
        # Linux counts threads for the entire UID, including Next and Chromium.
        "--nproc=2048",
        "--cpu=180",
        f"--fsize={LIMIT}",
        "--",
        *args,
    ]
    with (folder / "report").open("w+b") as result:
        proc = subprocess.Popen(
            cmd,
            cwd=folder,
            env={"PATH": os.defpath, "LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL,
            stdout=result,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            while proc.poll() is None:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                try:
                    proc.wait(timeout=0.4)
                except subprocess.TimeoutExpired:
                    tick(stage)
            if proc.returncode:
                raise ValueError("media operation failed")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        result.seek(0)
        return result.read(65536)


FF = [
    "ffmpeg",
    "-cpucount",
    "2",
    "-nostdin",
    "-v",
    "error",
    "-xerror",
    "-filter_threads",
    "1",
    "-threads",
    "2",
]
ENC = [
    "-map_metadata",
    "-1",
    "-map_chapters",
    "-1",
    "-c:v",
    "libx264",
    "-threads",
    "2",
    "-preset",
    "veryfast",
    "-crf",
    "20",
    "-pix_fmt",
    "yuv420p",
    "-c:a",
    "aac",
    "-b:a",
    "128k",
    "-movflags",
    "+faststart",
]


def verify(
    folder: Path,
    name: str,
    size: tuple[int, int],
    duration: int,
    tick: Tick,
    stage: int,
    deadline: float,
) -> bytes:
    path = folder / name
    if not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("size")
    probe = json.loads(
        run(
            folder,
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                name,
            ],
            tick,
            stage,
            deadline,
        )
    )
    fmt = probe["format"]
    video, audio = probe["streams"]
    if (
        "mp4" not in fmt["format_name"].split(",")
        or video["codec_name"] != "h264"
        or audio["codec_name"] != "aac"
        or video["pix_fmt"] != "yuv420p"
        or (video["width"], video["height"]) != size
        or any(abs(float(item["duration"]) * 1000 - duration) > 110 for item in [fmt, video, audio])
        or any(
            set(item.get("tags", {}))
            - {
                "major_brand",
                "minor_version",
                "compatible_brands",
                "encoder",
                "language",
                "handler_name",
                "vendor_id",
            }
            for item in [fmt, video, audio]
        )
    ):
        raise ValueError("invalid output")
    run(
        folder,
        [
            *FF,
            "-protocol_whitelist",
            "file",
            "-i",
            name,
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-f",
            "null",
            "-",
        ],
        tick,
        stage,
        deadline,
    )
    return path.read_bytes()


def render(
    req: MediaRequest, audio: bytes, *, text: str, language: str, fixture: bool, tick: Tick
) -> tuple[bytes, bytes, int]:
    duration = check_audio(audio)
    validate_cues(req.captions, text, language, duration)
    w, h = SIZES[req.ratio]
    if req.operation != "faceless" or w * h > settings.max_frame_pixels:
        raise ValueError("dimensions")
    if req.sources or not fixture:
        (source,) = req.sources
        if (
            source.project_id != req.project_id
            or source.mime != "audio/wav"
            or source.size_bytes != len(audio)
            or source.sha256 != sha256(audio).hexdigest()
        ):
            raise ValueError("source")
    bg, accent, _ = STYLES[req.template_id]
    top = h // 3
    shapes = {
        "minimal": f"drawbox=x={w // 2 - 60}:y={top}:w=120:h=8",
        "story": f"drawbox=x=64:y={top}:w=7:h={top}",
        "lesson": f"drawbox=x=110:y={2 * top}:w={w - 220}:h=6",
    }
    fx = (
        shapes[req.template_id]
        + f":color=0x{accent}:t=fill,ass=caption.ass:shaping=complex,fade=in:d=0.10,fade=out:st={duration / 1000 - 0.12}:d=0.12"
    )
    deadline = time.monotonic() + TIMEOUT
    with TemporaryDirectory(prefix="studio-") as root:
        folder = Path(root)
        (folder / "voice.wav").write_bytes(audio)
        (folder / "caption.ass").write_text(subtitles(req, fixture), encoding="utf8")
        run(
            folder,
            [
                *FF,
                "-f",
                "lavfi",
                "-i",
                f"color=c=0x{bg}:s={w}x{h}:r=25:d={duration / 1000}",
                "-protocol_whitelist",
                "file",
                "-f",
                "wav",
                "-i",
                "voice.wav",
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-vf",
                fx,
                *ENC,
                "final.mp4",
            ],
            tick,
            22,
            deadline,
        )
        final = verify(folder, "final.mp4", (w, h), duration, tick, 55, deadline)
        run(
            folder,
            [
                *FF,
                "-protocol_whitelist",
                "file",
                "-i",
                "final.mp4",
                "-vf",
                f"scale={w // 3}:{h // 3},drawtext=text=PREVIEW:fontsize=18:fontcolor=white:box=1:boxcolor=black:x=12:y=h-40",
                *ENC,
                "preview.mp4",
            ],
            tick,
            66,
            deadline,
        )
        preview = verify(folder, "preview.mp4", (w // 3, h // 3), duration, tick, 75, deadline)
        return final, preview, duration


def clean_pcm(data: bytes, *, preview: bool = False) -> bytes:
    """Repack only the PCM samples and required headers. Lower preview fidelity."""
    clean = BytesIO()
    with wave.open(BytesIO(data), "rb") as src, wave.open(clean, "wb") as dst:
        dst.setparams(src.getparams())
        frames = src.readframes(src.getnframes())
        if preview:
            dst.setsampwidth(1)
            frames = frames[1::2].translate(bytes(i ^ 128 for i in range(256)))
        dst.writeframes(frames)
    return clean.getvalue()
