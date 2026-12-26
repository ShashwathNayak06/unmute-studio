"""Core data access. Caller supplies the verified identity and owns the transaction."""

from uuid import UUID

from app.models.platform import Idea, Project
from app.schemas.ideas import IdeaCreate, IdeaFields, IdeaRecord, ProjectSummary
from sqlalchemy import func, select, tuple_, update
from sqlalchemy.orm import Session


class StaleIdeaVersion(Exception):
    pass


class MissingProject(Exception):
    pass


class ArchivedProject(Exception):
    pass


class InvalidIdeaCursor(Exception):
    pass


def scope(owner_id: UUID):
    # Saved ideas remain accessible after their source is archived.
    return Idea.project_id.in_(select(Project.id).where(Project.owner_id == owner_id))


def records(owner_id: UUID):
    return (
        select(
            Idea.id,
            Project.owner_id,
            Idea.project_id,
            Idea.title,
            Idea.story,
            Idea.language,
            Idea.version,
            Idea.created_at,
            Idea.updated_at,
            Project.archived_at.is_not(None).label("source_archived"),
        )
        .join(Project, Project.id == Idea.project_id)
        .where(Project.owner_id == owner_id, Idea.deleted_at.is_(None))
    )


class IdeaRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_project(self, *, project_id: UUID, owner_id: UUID) -> ProjectSummary | None:
        row = self.db.scalar(
            select(Project)
            .where(Project.id == project_id, Project.owner_id == owner_id)
            .execution_options(populate_existing=True)
        )
        return (
            ProjectSummary(
                row.id, row.owner_id, row.mode, row.language, row.archived_at is not None
            )
            if row
            else None
        )

    def create(
        self, *, owner_id: UUID, project_id: UUID, title: str, story: str, language: str
    ) -> IdeaRecord:
        fields = IdeaCreate(title=title, story=story, language=language)
        source = self.db.execute(
            select(Project.archived_at)
            .where(Project.id == project_id, Project.owner_id == owner_id)
            .with_for_update()
        ).one_or_none()
        if source is None:
            raise MissingProject
        if source.archived_at:
            raise ArchivedProject
        row = Idea(project_id=project_id, **fields.model_dump())
        self.db.add(row)
        self.db.flush()
        return IdeaRecord(
            row.id,
            owner_id,
            row.project_id,
            row.title,
            row.story,
            row.language,
            row.version,
            row.created_at,
            row.updated_at,
        )

    def list_for_owner(
        self, *, owner_id: UUID, limit: int, cursor: UUID | None
    ) -> tuple[list[IdeaRecord], UUID | None]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be 1 to 100")
        stmt = records(owner_id)
        if cursor is not None:
            # A deleted boundary is still a valid position for its owner.
            stamp = self.db.scalar(
                select(Idea.created_at).where(scope(owner_id), Idea.id == cursor)
            )
            if stamp is None:
                raise InvalidIdeaCursor
            stmt = stmt.where(tuple_(Idea.created_at, Idea.id) < tuple_(stamp, cursor))
        rows = (
            self.db.execute(stmt.order_by(Idea.created_at.desc(), Idea.id.desc()).limit(limit + 1))
            .mappings()
            .all()
        )
        next_cursor = rows[limit - 1]["id"] if len(rows) > limit else None
        return [IdeaRecord(**r) for r in rows[:limit]], next_cursor

    def get(self, *, idea_id: UUID, owner_id: UUID) -> IdeaRecord | None:
        row = self.db.execute(records(owner_id).where(Idea.id == idea_id)).mappings().one_or_none()
        return IdeaRecord(**row) if row else None

    def update(
        self, *, idea_id: UUID, owner_id: UUID, expected_version: int, title: str, story: str
    ) -> IdeaRecord | None:
        if type(expected_version) is not int or expected_version < 1:
            raise ValueError("expected_version must be positive")
        fields = IdeaFields(title=title, story=story)
        row = self.db.scalar(
            update(Idea)
            .where(
                scope(owner_id),
                Idea.id == idea_id,
                Idea.deleted_at.is_(None),
                Idea.version == expected_version,
            )
            .values(
                **fields.model_dump(), version=Idea.version + 1, updated_at=func.clock_timestamp()
            )
            .returning(Idea.id)
        )
        if row:
            return self.get(idea_id=row, owner_id=owner_id)
        if self.get(idea_id=idea_id, owner_id=owner_id):
            raise StaleIdeaVersion
        return None

    def delete(self, *, idea_id: UUID, owner_id: UUID) -> bool:
        return (
            self.db.scalar(
                update(Idea)
                .where(scope(owner_id), Idea.id == idea_id, Idea.deleted_at.is_(None))
                .values(
                    deleted_at=func.clock_timestamp(),
                    updated_at=func.clock_timestamp(),
                    version=Idea.version + 1,
                )
                .returning(Idea.id)
            )
            is not None
        )


class IdeaAccessError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class DiscoverRepositoryAdapter:
    """Per-request adapter for IdeaRepository and ProjectAccess. The caller commits."""

    def __init__(
        self, db: Session, *, owner_id: UUID, error_type: type[Exception] = IdeaAccessError
    ):
        self._repo = IdeaRepository(db)
        self._owner = owner_id
        self._error = error_type

    def _check(self, supplied: UUID) -> None:
        if supplied != self._owner:
            raise self._error("not_found", "Resource not found")

    def get_project(self, project_id: UUID) -> ProjectSummary | None:
        return self._repo.get_project(owner_id=self._owner, project_id=project_id)

    def get(self, idea_id: UUID) -> IdeaRecord | None:
        return self._repo.get(owner_id=self._owner, idea_id=idea_id)

    def create(
        self, *, owner_id: UUID, project_id: UUID, title: str, story: str, language: str
    ) -> IdeaRecord:
        self._check(owner_id)
        try:
            return self._repo.create(
                owner_id=self._owner,
                project_id=project_id,
                title=title,
                story=story,
                language=language,
            )
        except MissingProject:
            raise self._error("not_found", "Project not found") from None
        except ArchivedProject:
            raise self._error("archived_source", "Project is archived") from None
        except ValueError:
            raise self._error("invalid_request", "Invalid idea") from None

    def list_for_owner(
        self, *, owner_id: UUID, limit: int, cursor: UUID | None
    ) -> tuple[list[IdeaRecord], UUID | None]:
        self._check(owner_id)
        try:
            return self._repo.list_for_owner(owner_id=self._owner, limit=limit, cursor=cursor)
        except InvalidIdeaCursor:
            raise self._error("invalid_cursor", "Invalid cursor") from None
        except ValueError:
            raise self._error("invalid_request", "Invalid page size") from None

    def update(
        self, *, idea_id: UUID, expected_version: int, title: str, story: str
    ) -> IdeaRecord | None:
        try:
            row = self._repo.update(
                owner_id=self._owner,
                idea_id=idea_id,
                expected_version=expected_version,
                title=title,
                story=story,
            )
        except StaleIdeaVersion:
            raise self._error("stale_revision", "Reload the idea") from None
        except ValueError:
            raise self._error("invalid_request", "Invalid update") from None
        # The published service treats None as stale even after concurrent deletion.
        if row is None:
            raise self._error("not_found", "Idea not found")
        return row

    def delete(self, *, idea_id: UUID, owner_id: UUID) -> bool:
        self._check(owner_id)
        return self._repo.delete(idea_id=idea_id, owner_id=self._owner)
