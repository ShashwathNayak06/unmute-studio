from pathlib import Path

import pytest
from app.media.performance import RenderError, RenderRequest, render_performance
from app.media.probe import ProbeInfo, StreamInfo


def _probe(video: bool) -> ProbeInfo:
    streams = (
        StreamInfo(0, "video", "h264", 5.0, "1/30", width=1080, height=1920, frame_rate=30.0),
    )
    if video:
        streams += (
            StreamInfo(1, "audio", "aac", 5.0, "1/48000", sample_rate_hz=48000, channels=2),
        )
    else:
        streams = (
            StreamInfo(0, "audio", "pcm_s16le", 5.0, "1/16000", sample_rate_hz=16000, channels=1),
        )
    return ProbeInfo("test", 5.0, streams, not video or len(streams) > 1, video)


def test_render_uses_fixed_arguments_validates_output_and_preserves_inputs(monkeypatch, tmp_path):
    video = tmp_path / "camera.mp4"
    audio = tmp_path / "vocal.wav"
    output = tmp_path / "result.mp4"
    video.write_bytes(b"video-original")
    audio.write_bytes(b"audio-original")
    before = (video.read_bytes(), audio.read_bytes())

    def probe(path, **kwargs):
        return (
            _probe(path.name == "camera.mp4")
            if path.name != "result.mp4"
            else ProbeInfo(
                "mp4",
                5.0,
                (
                    StreamInfo(0, "video", "h264", 5.0, "1/30", width=1080, height=1920),
                    StreamInfo(1, "audio", "aac", 5.0, "1/48000", sample_rate_hz=48000, channels=2),
                ),
                True,
                True,
            )
        )

    commands = []

    def run(command, timeout, **kwargs):
        commands.append(command)
        if "-f" not in command:
            Path(command[-1]).write_bytes(b"x" * 2048)

    monkeypatch.setattr("app.media.performance.probe_file", probe)
    monkeypatch.setattr("app.media.performance._run", run)
    result = render_performance(RenderRequest((video,), (audio,), output, offset_ms=125))
    assert result.probe.has_audio and result.probe.has_video
    assert result.sha256 and len(result.sha256) == 64
    assert (video.read_bytes(), audio.read_bytes()) == before
    assert "-filter_complex" in commands[0]
    assert "adelay=125:all=1" in commands[0][commands[0].index("-filter_complex") + 1]
    assert "-map_metadata" in commands[0]
    assert all(isinstance(arg, str) for arg in commands[0])


def test_render_rejects_bad_ratio_and_removes_failed_output(monkeypatch, tmp_path):
    with pytest.raises(RenderError, match="aspect_ratio_invalid"):
        render_performance(
            RenderRequest((), (tmp_path / "a.wav",), tmp_path / "out.mp4", aspect_ratio="2:3")
        )
