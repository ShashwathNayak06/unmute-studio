"""Compose from the corrected source. Prior versions are editing context only."""

from pydantic import ValidationError

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express_drafts import (
    CarouselBody,
    CarouselDraft,
    DraftInput,
    Flag,
    IdeaDraftInput,
    PostBody,
    PostDraft,
    ScriptBody,
    ScriptDraft,
    StructuredDraft,
)
from app.services.authenticity import check_authenticity, scripts


def compose_draft(
    request: DraftInput | IdeaDraftInput,
    source: str,
    previous: str | None,
    preferences: dict,
    llm: LanguageModel,
) -> tuple[StructuredDraft, list[Flag]]:
    context = {"language": request.language, "user_text": source}
    if "approved_profile" in preferences:
        context["approved_profile"] = preferences["approved_profile"]
    if previous:
        context["history"] = [{"role": "assistant", "language": request.language, "text": previous}]
    task = {"post": "draft", "carousel": "carousel", "faceless": "script"}[request.format]
    raw = llm.compose(task, context)
    draft: StructuredDraft
    try:
        if request.format == "carousel":
            slides = CarouselBody.model_validate(raw, strict=True)
            draft = CarouselDraft(language=request.language, body=slides)
            output = "\n".join(slides.slides)
            field = "body.slides"
        elif request.format == "faceless":
            script = ScriptBody.model_validate(raw, strict=True)
            draft = ScriptDraft(language=request.language, body=script)
            output = script.script
            field = "body.script"
        else:
            body = PostBody.model_validate(raw, strict=True)
            draft = PostDraft(language=request.language, body=body)
            output = body.text
            field = "body.text"
    except ValidationError:
        raise ProviderError("invalid_provider_response") from None
    if not scripts(source).issubset(scripts(output)):
        raise ProviderError("language_mismatch")
    flags = check_authenticity(source, output)
    for flag in flags:
        flag.field = field
    return draft, flags
