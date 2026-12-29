from uuid import uuid4

import pytest
from app.media import faceless
from app.schemas.director import MediaRequest


@pytest.mark.parametrize(
    ("ratio", "template", "language"),
    [("9:16", "minimal", "kn"), ("1:1", "lesson", "hi"), ("16:9", "story", "en")],
)
def test_real_media(ratio, template, language, tmp_path):
    n, audio = faceless.sample(language, language)
    req = MediaRequest(
        job_id=uuid4(),
        project_id=uuid4(),
        revision_id=uuid4(),
        operation="faceless",
        sources=[],
        ratio=ratio,
        template_id=template,
        captions=n.captions,
    )
    text = " ".join(c.text for c in n.captions)
    final, preview, ms = faceless.render(
        req, audio, text=text, language=language, fixture=True, tick=lambda _: None
    )
    assert final[4:8] == preview[4:8] == b"ftyp" and final != preview
    assert ms == n.duration_ms
    (tmp_path / "final.mp4").write_bytes(final)
    print(ratio, template, language, ms, len(final), tmp_path)


def test_bad_captions():
    n, _ = faceless.sample("hi", "hi")
    text = " ".join(c.text for c in n.captions)
    for change in (
        dict(end_ms=4000),
        dict(text="{bad}"),
        dict(language="en"),
        dict(start_ms=1),
        dict(text="different"),
    ):
        cues = [n.captions[0], n.captions[1].model_copy(update=change)]
        with pytest.raises(ValueError):
            faceless.validate_cues(cues, text, "hi", n.duration_ms)
