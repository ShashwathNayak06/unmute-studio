from uuid import UUID

from app.schemas.platform import JobView, ProjectView, Wire


class ProjectPage(Wire):
    items: list[ProjectView]
    next_cursor: UUID | None = None


class JobPage(Wire):
    items: list[JobView]
    next_cursor: UUID | None = None
