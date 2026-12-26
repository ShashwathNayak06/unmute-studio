from typing import Annotated, Literal, get_args
from uuid import UUID

from app.schemas.platform import Wire
from app.schemas.revisions import RevisionView
from pydantic import AwareDatetime, Field, StrictBool

Category = Literal[
    "email", "url", "government_id", "phone", "handle", "address", "name", "financial", "birth_date"
]


class Preferences(Wire):
    enabled: StrictBool = True
    identity: Literal["anonymous", "pseudonymous", "personal"] = "anonymous"
    categories: list[Category] = Field(
        default_factory=lambda: list(get_args(Category)), max_length=9
    )


class Finding(Wire):
    id: UUID
    revision_id: UUID
    category: Category
    start: int
    end: int
    suggestion: str
    confidence: Literal["high", "possible"]


class Decision(Wire):
    id: UUID
    choice: Literal["accept", "reject", "custom", "unresolved"]
    replacement: str | None = Field(None, max_length=200, pattern=r"^[^\x00]*$")


class Expected(Wire):
    revision_id: UUID | None
    version: int = Field(ge=0, strict=True)


class Configure(Expected):
    action: Literal["configure"]
    settings: Preferences


class Scan(Expected):
    action: Literal["scan"]


class Review(Expected):
    action: Literal["review"]
    review_id: UUID
    decisions: list[Decision] = Field(max_length=500)
    acknowledge: StrictBool = False


class Approve(Expected):
    action: Literal["approve"]
    review_id: UUID
    confirm: StrictBool


class Revoke(Expected):
    action: Literal["revoke"]
    approval_id: UUID


Command = Annotated[Configure | Scan | Review | Approve | Revoke, Field(discriminator="action")]


class State(Expected):
    settings: Preferences
    review_id: UUID | None
    findings: list[Finding]
    decisions: list[Decision]
    acknowledged: bool
    reviewed: bool
    approval_id: UUID | None
    approved_at: AwareDatetime | None
    stale: bool
    export_ready: Literal[False] = False
    revision: RevisionView | None = None


class ExportGrant(Wire):
    project_id: UUID
    owner_id: UUID
    revision_id: UUID
    approval_id: UUID
    review_id: UUID
    output_id: UUID
    asset_hashes: dict[UUID, Annotated[str, Field(pattern="^[a-f0-9]{64}$")]] = Field(min_length=1)
    authorized_at: AwareDatetime
