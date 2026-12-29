import array

import pytest
from app.media.audio import (
    AudioError,
    EnhancementSettings,
    _filters,
    analyze_audio,
    enhance_audio,
    extract_wav,
)


def test_audio_analysis_measures_levels_clipping_and_silence(monkeypatch, tmp_path):
    values = array.array("h", [0] * 16_000 + [16_000] * 16_000 + [32767] * 100 + [0] * 16_000)
    monkeypatch.setattr("app.media.audio._decode_pcm", lambda path, timeout: values)
    result = analyze_audio(tmp_path / "mock.wav")
    assert result.duration_ms == 3006
    assert result.peak_dbfs == pytest.approx(0, abs=0.01)
    assert result.clipping_samples == 100
    assert result.silence_intervals[0].start_ms == 0
    assert result.noise_floor_dbfs < -40


def test_filter_settings_are_allowlisted_and_bounded():
    filters = _filters(
        EnhancementSettings(
            noise_reduction=0.5, hum_reduction=True, eq_preset="vocal", compression=0.5
        )
    )
    assert any(item.startswith("afftdn=") for item in filters)
    assert any("equalizer=f=50" in item for item in filters)
    assert any(item.startswith("acompressor=") for item in filters)
    with pytest.raises(AudioError, match="enhancement_setting_invalid"):
        _filters(EnhancementSettings(eq_preset="untrusted"))


def test_audio_outputs_never_replace_existing_files(tmp_path):
    source = tmp_path / "original.wav"
    source.write_bytes(b"keep the source")
    target = tmp_path / "existing.wav"
    target.write_bytes(b"keep the other target")
    with pytest.raises(AudioError, match="audio_path_invalid"):
        extract_wav(source, target)
    with pytest.raises(AudioError, match="audio_path_invalid"):
        enhance_audio(source, target, EnhancementSettings())
    assert source.read_bytes() == b"keep the source"
    assert target.read_bytes() == b"keep the other target"
