"""DEV FIXTURE. No storage, auth or external requests."""

import os
from contextlib import nullcontext
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.media import carousel
from app.schemas.express_drafts import CarouselDraft
from pydantic import ValidationError

REQ = carousel.CarouselRequest(
    job_id=uuid4(),
    project_id=uuid4(),
    revision_id=uuid4(),
    operation="carousel",
    ratio="1:1",
    template_id="minimal",
    sources=[],
)
ATTACK = '</article><script>alert(1)</script><img src="https://example.invalid"><b>&'
DRAFT = CarouselDraft(language="kn", body={"slides": ["ನನ್ನ ಕಥೆ • मेरी कहानी", ATTACK]})


@pytest.mark.parametrize(
    "change",
    [
        {"operation": "text"},
        {"template_id": "file:///secret"},
        {"ratio": "9:16"},
        {"sources": [{}]},
        {"url": "https://example.invalid"},
    ],
)
def test_no_external_inputs(change):
    with pytest.raises(ValidationError):
        carousel.CarouselRequest.model_validate(REQ.model_dump() | change)


def test_escape():
    html = carousel._document(ATTACK, '"><svg>', 1, 2)
    assert all(x not in html for x in ("<script", "<img", "<svg"))
    assert "&lt;script&gt;" in html and "default-src 'none'" in html


class Writer:
    def __init__(self):
        self.items = []

    def stage(self, *, project_id, data, mime, filename_hint):
        assert project_id == REQ.project_id and mime == "image/png"
        self.items.append((filename_hint, data))
        return SimpleNamespace(
            staging_handle=str(uuid4()),
            mime=mime,
            size_bytes=len(data),
            sha256=sha256(data).hexdigest(),
        )


def test_order_and_approval(monkeypatch):
    writer = Writer()
    mock = Mock(return_value=[b"first", b"second"])
    monkeypatch.setattr(carousel, "_capture", mock)
    with pytest.raises(carousel.RenderError, match="approval_changed"):
        carousel.render_carousel(REQ, approved=lambda _: None, writer=writer)
    mock.assert_not_called()
    with pytest.raises(carousel.RenderError, match="approval_changed"):
        carousel.render_carousel(REQ, approved=Mock(side_effect=[DRAFT, None]), writer=writer)
    assert not writer.items
    result = carousel.render_carousel(
        REQ, approved=lambda req: DRAFT if req == REQ else None, writer=writer
    )
    assert writer.items == [("slide-01.png", b"first"), ("slide-02.png", b"second")]
    assert [o.slide_index for o in result.outputs] == [1, 2]
    assert [o.sha256 for o in result.outputs] == [
        sha256(data).hexdigest() for _, data in writer.items
    ]


def test_reject_bad_receipt(monkeypatch):
    monkeypatch.setattr(carousel, "_capture", lambda *_: [b"first", b"second"])
    with pytest.raises(carousel.RenderError, match="invalid_artifact"):
        carousel.render_carousel(REQ, approved=lambda _: DRAFT, writer=Mock())


def test_foreign_project_never_reaches_browser(monkeypatch):
    capture = Mock()
    monkeypatch.setattr(carousel, "_capture", capture)
    other = REQ.model_copy(update={"project_id": uuid4()})
    with pytest.raises(carousel.RenderError, match="approval_changed"):
        carousel.render_carousel(
            other, approved=lambda req: DRAFT if req == REQ else None, writer=Writer()
        )
    capture.assert_not_called()


def test_isolation_and_cleanup_on_failure(monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    engine = Mock()
    manager = nullcontext(engine)
    monkeypatch.setattr(playwright, "sync_playwright", lambda: manager)
    browser = engine.chromium.launch.return_value
    context = browser.new_context.return_value
    writer = Writer()
    monkeypatch.setattr(carousel, "_slide", Mock(side_effect=[b"first", RuntimeError(ATTACK)]))
    with pytest.raises(carousel.RenderError, match="^render_failed$"):
        carousel.render_carousel(REQ, approved=lambda _: DRAFT, writer=writer)
    assert engine.chromium.launch.call_args.kwargs["chromium_sandbox"]
    config = browser.new_context.call_args.kwargs
    assert config["offline"] and not config["java_script_enabled"]
    assert config["service_workers"] == "block" and not config["accept_downloads"]
    pattern, block = context.route.call_args.args
    assert pattern == "**/*"
    route = Mock()
    block(route)
    route.abort.assert_called_once()
    assert not writer.items
    browser.close.assert_called_once()


@pytest.mark.skipif(
    os.getenv("EXPRESS_RENDER_TEST") != "1", reason="Opt in with Playwright Chromium"
)
def test_real_render(monkeypatch):
    writer = Writer()
    original = carousel._slide

    def inspect(page, text, language, index, total):
        requests = []
        page.on("request", lambda _: requests.append(True))
        image = original(page, text, language, index, total)
        assert page.locator("article").text_content() == text
        assert not page.locator("script,img,iframe,svg").count()
        assert not requests
        assert page.evaluate("""async () => {
            try { await fetch('https://example.invalid/probe'); return false }
            catch { return true }
        }""")
        if index == 1:
            cdp = page.context.new_cdp_session(page)
            cdp.send("DOM.enable")
            cdp.send("CSS.enable")
            root = cdp.send("DOM.getDocument")["root"]
            node = cdp.send("DOM.querySelector", {"nodeId": root["nodeId"], "selector": "article"})
            fonts = cdp.send("CSS.getPlatformFontsForNode", node)["fonts"]
            assert any("Nirmala" in f["familyName"] or "Noto" in f["familyName"] for f in fonts)
            cdp.detach()
        else:
            with pytest.raises(carousel.RenderError, match="slide_overflow"):
                original(page, "line\n" * 80, language, 2, 2)
        return image

    monkeypatch.setattr(carousel, "_slide", inspect)
    try:
        result = carousel.render_carousel(
            REQ,
            approved=lambda _: DRAFT,
            writer=writer,
            channel="chrome" if os.getenv("EXPRESS_CHROME") == "1" else None,
        )
    except carousel.RenderError as error:
        if error.__context__:
            raise error.__context__ from None
        raise
    assert len(result.outputs) == 2
    for _, data in writer.items:
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        assert data[16:24] == (1080).to_bytes(4, "big") * 2
    assert writer.items[0][1] != writer.items[1][1]
