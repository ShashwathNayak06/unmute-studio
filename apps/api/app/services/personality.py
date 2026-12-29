"""Only explicit profile writes persist. Never cache a profile on a queued job."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pydantic import ValidationError

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express import language_tag
from app.schemas.personality import ConsentState, Profile, StyleProposal, StyleSample


class ConsentConflict(Exception):
    """Core must also raise this on a failed conditional mutation."""


@dataclass(frozen=True)
class Snapshot:
    profile: Profile
    version: UUID


class ProfileRepository(Protocol):
    """Read fresh by owner. Compare and write atomically, rotating version on every write."""

    def read(self, owner: UUID) -> Snapshot | None: ...

    def write(self, owner: UUID, profile: Profile, expected: UUID | None) -> None:
        """None requires an absent profile."""
        ...

    def delete(self, owner: UUID, expected: UUID) -> None: ...


def state(row: Snapshot | None) -> ConsentState:
    if row is None:
        return "unset"
    return "enabled" if row.profile.learning_consent else "disabled"


class Personality:
    def __init__(self, repository: ProfileRepository):
        self.repository = repository

    def get(self, owner: UUID) -> Profile | None:
        row = self.repository.read(owner)
        return row.profile if row else None

    def save(self, owner: UUID, profile: Profile, expected: ConsentState | None) -> Profile:
        row = self.repository.read(owner)
        if expected is not None and state(row) != expected:
            raise ConsentConflict
        self.repository.write(owner, profile, row.version if row else None)
        return profile

    def delete(self, owner: UUID) -> bool:
        row = self.repository.read(owner)
        if not row:
            return False
        self.repository.delete(owner, row.version)
        return True

    def generation_context(self, owner: UUID) -> dict:
        """Merge into a newly constructed provider context immediately before compose."""
        return self.generation_snapshot(owner)[0]

    def generation_snapshot(self, owner: UUID) -> tuple[dict, UUID | None]:
        """Carry the version to Core so a late draft cannot use revoked preferences."""
        row = self.repository.read(owner)
        if not row or not row.profile.learning_consent:
            return {}, None
        profile = row.profile
        fields = profile.model_dump(exclude={"learning_consent"})
        preferences = {key: value for key, value in fields.items() if value}
        if not preferences:
            return {}, None
        return {"approved_profile": {"learning_consent": True, **preferences}}, row.version

    def suggest(self, owner: UUID, sample: StyleSample, llm: LanguageModel) -> StyleProposal:
        before = self.repository.read(owner)
        if not before or not before.profile.learning_consent:
            raise ConsentConflict
        reply = llm.compose(
            "style", {"language": language_tag(sample.language), "user_text": sample.text}
        )
        after = self.repository.read(owner)
        if not after or not after.profile.learning_consent or before.version != after.version:
            raise ConsentConflict
        try:
            return StyleProposal.model_validate(reply)
        except ValidationError:
            raise ProviderError("invalid_provider_response") from None
