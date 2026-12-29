"""Use Discover's owner checks and pin the version the creator actually reviewed."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.express import language_tag
from app.schemas.express_drafts import IdeaDraftInput
from app.services.ideas import MAX_STORY_LENGTH, IdeaService, IdeaServiceError


def scoped_ideas(db: Session, owner: UUID) -> IdeaService | None:
    """Use Core's per-owner repository once integrated. No fallback to local data."""
    try:
        from app.repositories.ideas import DiscoverRepositoryAdapter
    except ModuleNotFoundError as exc:
        if exc.name != "app.repositories.ideas":
            raise
        return None
    adapter = DiscoverRepositoryAdapter(db, owner_id=owner, error_type=IdeaServiceError)
    return IdeaService(adapter, adapter)


def reviewed_story(
    ideas: IdeaService, owner: UUID, project: UUID, request: IdeaDraftInput, version: int
) -> str:
    result = ideas.prepare_express_handoff(
        owner, idea_id=request.idea_id, target_project_id=project
    )
    current = ideas.get_idea(owner, request.idea_id)
    if (
        result.target_project_id != project
        or result.idea_id != request.idea_id
        or current.version != version
        or current.source_archived
        or current.story != result.story
        or current.language != result.language
        or current.project_id != result.source_project_id
    ):
        raise IdeaServiceError("stale_idea", "Review the current story again.")
    if (
        not result.story.strip()
        or len(result.story) > MAX_STORY_LENGTH
        or "\x00" in result.story
        or language_tag(result.language) != request.language
    ):
        raise IdeaServiceError("invalid_handoff", "Invalid story or language.")
    return result.story
