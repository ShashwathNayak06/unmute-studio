"""Worker-only square carousel. Core owns approval, staging cleanup and publication."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from html import escape
from typing import TYPE_CHECKING, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.express_drafts import CarouselDraft

if TYPE_CHECKING:
    from playwright.sync_api import Page


class CarouselRequest(BaseModel):
    """Validate the carousel subset of Core MediaRequest after model_dump()."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    job_id: UUID
    project_id: UUID
    revision_id: UUID
    operation: Literal["carousel"]
    ratio: Literal["1:1"]
    template_id: Literal["minimal"]
    sources: list[object] = Field(max_length=0)
    captions: list[object] = Field(default_factory=list, max_length=0)


class Receipt(Protocol):
    staging_handle: str
    mime: str
    size_bytes: int
    sha256: str


class Writer(Protocol):
    def stage(self, *, project_id: UUID, data: bytes, mime: str, filename_hint: str) -> Receipt: ...


@dataclass(frozen=True)
class Artifact:
    staging_handle: str
    mime: str
    size_bytes: int
    sha256: str
    slide_index: int
    duration_ms: None = None


@dataclass(frozen=True)
class MediaResult:
    outputs: list[Artifact]
    warnings: list[str]


class RenderError(Exception):
    def __init__(self, code: str, slide_index: int | None = None):
        super().__init__(code)
        self.code = code
        self.slide_index = slide_index


_STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#281955;background:radial-gradient(circle at 100% 0,#ded4ff,transparent 52%),#f8f6ff;
font:600 32px Arial,sans-serif;padding:84px;height:1080px;display:flex;flex-direction:column;justify-content:space-between}
header,footer{display:flex;align-items:center;gap:18px}
header{letter-spacing:-1px}
i{display:flex;align-items:center;justify-content:center;gap:6px;width:68px;height:68px;border-radius:22px;background:#5135c9}
b{width:6px;border-radius:8px;background:white}
main{width:912px;height:684px;display:flex;align-items:center}
article{width:100%;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.35;
font-family:Arial,"Noto Sans","Nirmala UI","Noto Sans Devanagari","Noto Sans Kannada","Noto Naskh Arabic",sans-serif}
footer{color:#5135c9;font-size:28px;font-variant-numeric:tabular-nums}
span{height:10px;flex:1;border-radius:8px;background:#ded4ff}
.active{background:#5135c9}
"""


def _document(text: str, language: str, index: int, total: int) -> str:
    bars = "".join(f'<b style="height:{h}px"></b>' for h in (15, 32, 42, 22))
    track = "".join(
        '<span class="active"></span>' if i <= index else "<span></span>"
        for i in range(1, total + 1)
    )
    return f"""<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>{_STYLE}</style><header><i>{bars}</i>Unmute Studio</header>
<main><article lang="{escape(language)}" dir="auto">{escape(text)}</article></main>
<footer>{track} {index:02} / {total:02}</footer>"""


def _slide(page: "Page", text: str, language: str, index: int, total: int) -> bytes:
    page.set_content(_document(text, language, index, total))
    # Only this constant automation script runs. Document scripts are disabled.
    fits = page.evaluate("""async () => {
        await document.fonts.ready;
        const el=document.querySelector('article');
        for(let px=88;px>=36;px-=2){
            el.style.fontSize=px+'px';
            if(el.scrollHeight<=684 && el.scrollWidth<=912) return true;
        }
        return false;
    }""")
    if not fits:
        raise RenderError("slide_overflow", index)
    return page.screenshot(type="png", animations="disabled", timeout=8000)


def _capture(
    draft: CarouselDraft, check: Callable[[], None], channel: Literal["chrome"] | None
) -> list[bytes]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RenderError("renderer_unavailable") from None
    images = []
    with sync_playwright() as engine:
        browser = engine.chromium.launch(
            channel=channel,
            headless=True,
            chromium_sandbox=True,
            timeout=15000,
            args=[
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-sync",
            ],
        )
        try:
            context = browser.new_context(
                viewport={"width": 1080, "height": 1080},
                device_scale_factor=1,
                java_script_enabled=False,
                offline=True,
                service_workers="block",
                accept_downloads=False,
            )
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            page.set_default_timeout(8000)
            slides = draft.body.slides
            for index, text in enumerate(slides, 1):
                check()
                images.append(_slide(page, text, draft.language, index, len(slides)))
        finally:
            browser.close()
    return images


def render_carousel(
    request: CarouselRequest,
    *,
    approved: Callable[[CarouselRequest], CarouselDraft | None],
    writer: Writer,
    channel: Literal["chrome"] | None = None,
) -> MediaResult:
    """Core callback resolves the current approved revision under its owner and job lease."""
    if channel not in (None, "chrome"):
        raise RenderError("invalid_request")

    def resolve() -> CarouselDraft:
        value = approved(request)
        if not isinstance(value, CarouselDraft):
            raise RenderError("approval_changed")
        return CarouselDraft.model_validate(value.model_dump())

    draft = resolve()

    def check() -> None:
        if resolve() != draft:
            raise RenderError("approval_changed")

    try:
        images = _capture(draft, check, channel)
    except RenderError:
        raise
    except Exception:
        raise RenderError("render_failed") from None
    outputs = []
    handles = set()
    for index, data in enumerate(images, 1):
        check()
        receipt = writer.stage(
            project_id=request.project_id,
            data=data,
            mime="image/png",
            filename_hint=f"slide-{index:02}.png",
        )
        digest = sha256(data).hexdigest()
        if (
            not receipt.staging_handle
            or receipt.staging_handle in handles
            or receipt.mime != "image/png"
            or receipt.size_bytes != len(data)
            or receipt.sha256 != digest
        ):
            raise RenderError("invalid_artifact", index)
        handles.add(receipt.staging_handle)
        outputs.append(Artifact(receipt.staging_handle, "image/png", len(data), digest, index))
    check()
    return MediaResult(outputs, [])
