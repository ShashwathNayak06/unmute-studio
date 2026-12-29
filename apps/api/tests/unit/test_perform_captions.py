from io import BytesIO

import pytest
from app.media.captions import CaptionError, Cue, to_webvtt, transcribe_speech, validate_cues


def test_caption_cues_allow_gaps_and_render_unicode():
    cues = [Cue(0, 700, "Namaskara, ನಮಸ್ಕಾರ", "kn-IN"), Cue(900, 1500, "Hello", "en-IN")]
    assert validate_cues(cues, 1600) == tuple(cues)
    assert "00:00:00.000 --> 00:00:00.700" in to_webvtt(cues, 1600)
    assert "ನಮಸ್ಕಾರ" in to_webvtt(cues, 1600)


@pytest.mark.parametrize(
    "cues,code",
    [
        ([Cue(-1, 1, "x", "en")], "caption_timing_invalid"),
        ([Cue(4, 4, "x", "en")], "caption_timing_invalid"),
        ([Cue(0, 1001, "x", "en")], "caption_out_of_bounds"),
        ([Cue(500, 600, "x", "en"), Cue(100, 200, "y", "en")], "caption_order_invalid"),
    ],
)
def test_caption_validation_rejects_invalid_cues(cues, code):
    with pytest.raises(CaptionError, match=code):
        validate_cues(cues, 1000)


def test_caption_serializer_escapes_markup_and_control_flow():
    value = to_webvtt([Cue(0, 800, "<script>hello</script> --> world", "en-IN")], 1000)
    assert "&lt;script&gt;" in value
    assert "-->" in value.splitlines()[3]
    assert "→" in value


def test_shared_stt_without_timing_does_not_invent_alignment():
    class Adapter:
        def transcribe(self, speech, mime, language=None):
            assert speech.read() == b"speech"
            return {"transcript": "Keep your own words", "language": "en-IN"}

    draft = transcribe_speech(Adapter(), BytesIO(b"speech"), "audio/wav", 4000, "en-IN")
    assert draft.text == "Keep your own words"
    assert draft.cues == ()
    assert draft.warnings == ("transcript_timing_requires_review",)


def test_shared_stt_accepts_only_bounded_timed_segments():
    class Adapter:
        def transcribe(self, speech, mime, language=None):
            return {
                "transcript": "Hello there",
                "language": "en-IN",
                "segments": [{"start_ms": 0, "end_ms": 900, "text": "Hello there"}],
            }

    draft = transcribe_speech(Adapter(), BytesIO(b"speech"), "audio/wav", 1000)
    assert draft.cues == (Cue(0, 900, "Hello there", "en-IN"),)
