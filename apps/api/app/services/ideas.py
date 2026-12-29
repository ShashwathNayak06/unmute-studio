"""Idea Bank domain service and Discover-to-Express handoff checks.

Owner: Sachit (Discover & Multilingual Content).
Repository and project access are injected protocols so ORM code stays in Core repositories.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

MAX_TITLE_LENGTH = 160
MAX_STORY_LENGTH = 5000
MAX_PAGE_LIMIT = 100


class IdeaServiceError(Exception):
    """Domain error using stable API error codes."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class IdeaRecord:
    id: UUID
    owner_id: UUID
    project_id: UUID
    title: str
    story: str
    language: str
    version: int
    created_at: datetime
    updated_at: datetime
    source_archived: bool = False


@dataclass(frozen=True)
class ProjectSummary:
    id: UUID
    owner_id: UUID
    mode: str
    language: str
    archived: bool = False


@dataclass(frozen=True)
class IdeaHandoffResult:
    """Text-only handoff payload; source Discover recordings remain private."""

    idea_id: UUID
    source_project_id: UUID
    target_project_id: UUID
    title: str
    story: str
    language: str


class IdeaRepository(Protocol):
    def create(
        self,
        *,
        owner_id: UUID,
        project_id: UUID,
        title: str,
        story: str,
        language: str,
    ) -> IdeaRecord: ...

    def list_for_owner(
        self,
        *,
        owner_id: UUID,
        limit: int,
        cursor: UUID | None,
    ) -> tuple[list[IdeaRecord], UUID | None]: ...

    def get(self, idea_id: UUID) -> IdeaRecord | None: ...

    def update(
        self,
        *,
        idea_id: UUID,
        expected_version: int,
        title: str,
        story: str,
    ) -> IdeaRecord | None: ...

    def delete(self, *, idea_id: UUID, owner_id: UUID) -> bool: ...


class ProjectAccess(Protocol):
    def get_project(self, project_id: UUID) -> ProjectSummary | None: ...


def _clean_text(value: str, *, field: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise IdeaServiceError("invalid_request", f"{field} must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise IdeaServiceError("invalid_request", f"{field} cannot be empty.")
    if len(cleaned) > max_length:
        raise IdeaServiceError("invalid_request", f"{field} exceeds {max_length} characters.")
    return cleaned


class IdeaService:
    """Owner-scoped Idea Bank lifecycle and Express conversion rules."""

    def __init__(self, repo: IdeaRepository, projects: ProjectAccess) -> None:
        self.repo = repo
        self.projects = projects

    def create_idea(
        self,
        actor_id: UUID,
        *,
        project_id: UUID,
        title: str,
        story: str,
        language: str,
    ) -> IdeaRecord:
        project = self.projects.get_project(project_id)
        if project is None or project.owner_id != actor_id:
            raise IdeaServiceError("not_found", "Project not found.")
        if project.archived:
            raise IdeaServiceError("archived_source", "Cannot save ideas from an archived project.")

        cleaned_title = _clean_text(title, field="title", max_length=MAX_TITLE_LENGTH)
        cleaned_story = _clean_text(story, field="story", max_length=MAX_STORY_LENGTH)
        cleaned_lang = _clean_text(language, field="language", max_length=64)

        return self.repo.create(
            owner_id=actor_id,
            project_id=project_id,
            title=cleaned_title,
            story=cleaned_story,
            language=cleaned_lang,
        )

    def list_ideas(
        self,
        actor_id: UUID,
        *,
        limit: int = 20,
        cursor: UUID | None = None,
    ) -> tuple[list[IdeaRecord], UUID | None]:
        if not (1 <= limit <= MAX_PAGE_LIMIT):
            raise IdeaServiceError("invalid_request", "Limit must be between 1 and 100.")
        return self.repo.list_for_owner(owner_id=actor_id, limit=limit, cursor=cursor)

    def get_idea(self, actor_id: UUID, idea_id: UUID) -> IdeaRecord:
        idea = self.repo.get(idea_id)
        if idea is None or idea.owner_id != actor_id:
            raise IdeaServiceError("not_found", "Idea not found.")
        return idea

    def update_idea(
        self,
        actor_id: UUID,
        idea_id: UUID,
        *,
        expected_version: int,
        title: str | None = None,
        story: str | None = None,
    ) -> IdeaRecord:
        if title is None and story is None:
            raise IdeaServiceError("invalid_request", "Provide title or story to update.")
        current = self.get_idea(actor_id, idea_id)
        if current.version != expected_version:
            raise IdeaServiceError("stale_revision", "Idea was updated elsewhere; reload first.")

        new_title = (
            _clean_text(title, field="title", max_length=MAX_TITLE_LENGTH)
            if title is not None
            else current.title
        )
        new_story = (
            _clean_text(story, field="story", max_length=MAX_STORY_LENGTH)
            if story is not None
            else current.story
        )
        updated = self.repo.update(
            idea_id=idea_id,
            expected_version=expected_version,
            title=new_title,
            story=new_story,
        )
        if updated is None:
            raise IdeaServiceError("stale_revision", "Idea was updated elsewhere; reload first.")
        return updated

    def delete_idea(self, actor_id: UUID, idea_id: UUID) -> None:
        self.get_idea(actor_id, idea_id)
        if not self.repo.delete(idea_id=idea_id, owner_id=actor_id):
            raise IdeaServiceError("not_found", "Idea not found.")

    def prepare_express_handoff(
        self,
        actor_id: UUID,
        *,
        idea_id: UUID,
        target_project_id: UUID,
    ) -> IdeaHandoffResult:
        """Verify ownership of both idea and Express project before copying story text."""
        idea = self.get_idea(actor_id, idea_id)
        if idea.source_archived:
            raise IdeaServiceError("archived_source", "Source project is archived.")

        target = self.projects.get_project(target_project_id)
        if target is None or target.owner_id != actor_id:
            raise IdeaServiceError("not_found", "Target project not found.")
        if target.archived:
            raise IdeaServiceError("archived_source", "Target project is archived.")
        if target.mode != "express":
            raise IdeaServiceError("invalid_handoff", "Target project must be an Express project.")

        return IdeaHandoffResult(
            idea_id=idea.id,
            source_project_id=idea.project_id,
            target_project_id=target.id,
            title=idea.title,
            story=idea.story,
            language=idea.language,
        )
