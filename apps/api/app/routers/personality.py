"""Core registers under /api/v1 with owner-scoped persistence and a managed LLM."""

from collections.abc import Iterator
from typing import Annotated

from app.core.auth import DB, Owner
from app.providers.sarvam.client import LanguageModel, ProviderError
from app.providers.sarvam.llm import SarvamLLM
from app.schemas.personality import ConsentState, Profile, StyleProposal, StyleSample
from app.services.express_runtime import provider
from app.services.personality import ConsentConflict, Personality
from fastapi import APIRouter, Depends, HTTPException, Response

router = APIRouter(prefix="/profile", tags=["personality"])


def get_personality(db: DB) -> Personality:
    from app.repositories.profiles import Profiles

    return Personality(Profiles(db))


def get_style_model() -> Iterator[LanguageModel]:
    try:
        with provider() as client:
            yield SarvamLLM(client)
    except ProviderError:
        raise HTTPException(503, "provider_unconfigured") from None


Service = Annotated[Personality, Depends(get_personality)]


@router.get("")
def read_profile(user: Owner, service: Service) -> Profile:
    profile = service.get(user.id)
    if profile is None:
        raise HTTPException(404, "profile_unset")
    return profile


@router.put("")
def put_profile(
    profile: Profile, user: Owner, service: Service, expected: ConsentState | None = None
) -> Profile:
    try:
        return service.save(user.id, profile, expected)
    except ConsentConflict:
        raise HTTPException(409, "consent_conflict") from None


@router.delete("", status_code=204)
def delete_profile(user: Owner, service: Service) -> Response:
    try:
        if not service.delete(user.id):
            raise HTTPException(404, "profile_unset")
    except ConsentConflict:
        raise HTTPException(409, "consent_conflict") from None
    return Response(status_code=204)


@router.post("/suggestions")
def preview_style(
    sample: StyleSample,
    user: Owner,
    service: Service,
    llm: Annotated[LanguageModel, Depends(get_style_model)],
) -> StyleProposal:
    try:
        return service.suggest(user.id, sample, llm)
    except ConsentConflict:
        raise HTTPException(409, "consent_conflict") from None
    except ProviderError as exc:
        errors = {
            "unsupported_language": 422,
            "provider_throttled": 429,
            "provider_timeout": 504,
            "invalid_provider_response": 502,
            "provider_unconfigured": 503,
        }
        if exc.code in errors:
            raise HTTPException(errors[exc.code], exc.code) from None
        raise HTTPException(503, "provider_unavailable") from None
