"""Proposal vocabulary only. No approval, paths, URLs or executable fields."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.express_drafts import ExpressFormat


class ProposalWire(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Transcribe(ProposalWire):
    op: Literal["transcribe"]
    asset_id: UUID


class Draft(ProposalWire):
    op: Literal["draft"]
    format: ExpressFormat


class Translate(ProposalWire):
    op: Literal["translate"]
    target_language: str = Field(min_length=2, max_length=16, strict=True)


class Narrate(ProposalWire):
    op: Literal["narrate"]
    language: str = Field(min_length=2, max_length=16, strict=True)


class Render(ProposalWire):
    op: Literal["render"]
    format: ExpressFormat


Step = Annotated[Transcribe | Draft | Translate | Narrate | Render, Field(discriminator="op")]


class Plan(ProposalWire):
    steps: list[Step] = Field(min_length=1, max_length=5)
