import array
import random

from app.media.sync import align_audio


def test_sync_recovers_positive_delayed_external_audio(monkeypatch, tmp_path):
    rng = random.Random(18)
    reference = array.array("h", (rng.randrange(-20_000, 20_001) for _ in range(10 * 200)))
    prefix = array.array("h", [0] * 50)
    external = prefix + reference
    monkeypatch.setattr(
        "app.media.sync._decode",
        lambda path, timeout: reference if path.name == "video" else external,
    )
    result = align_audio(tmp_path / "video", tmp_path / "vocal", max_offset_ms=1000)
    assert result.suggested_offset_ms == 250
    assert result.confidence == "high"
    assert result.applied_offset_ms == 250


def test_sync_weak_match_requires_review_or_manual_offset(monkeypatch, tmp_path):
    silence = array.array("h", [0] * (10 * 200))
    monkeypatch.setattr("app.media.sync._decode", lambda path, timeout: silence)
    weak = align_audio(tmp_path / "video", tmp_path / "vocal", max_offset_ms=1000)
    assert weak.confidence == "low"
    assert weak.applied_offset_ms is None
    assert "manual_review_required" in weak.warnings
    corrected = align_audio(
        tmp_path / "video", tmp_path / "vocal", manual_offset_ms=-125, max_offset_ms=1000
    )
    assert corrected.applied_offset_ms == -125
    assert "manual_offset_applied" in corrected.warnings
