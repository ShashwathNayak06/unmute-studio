"""Compose from the corrected source. Prior versions are editing context only."""

from pydantic import ValidationError

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express_drafts import DraftInput, Flag, PostBody, PostDraft
from app.services.authenticity import check_authenticity, scripts


def compose_post(
    request: DraftInput, previous: str | None, preferences: dict, llm: LanguageModel
) -> tuple[PostDraft, list[Flag]]:
    source = request.turn.text
    context = {"language": request.language, "user_text": source}
    if "approved_profile" in preferences:
        context["approved_profile"] = preferences["approved_profile"]
    if previous:
        context["history"] = [{"role": "assistant", "language": request.language, "text": previous}]
    raw = llm.compose("draft", context)
    try:
        body = PostBody.model_validate(raw, strict=True)
    except ValidationError:
        raise ProviderError("invalid_provider_response") from None
    if not scripts(source).issubset(scripts(body.text)):
        raise ProviderError("language_mismatch")
    post = PostDraft(language=request.language, body=body)
    return post, check_authenticity(source, body.text)
