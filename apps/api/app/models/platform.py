from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column


class Base(DeclarativeBase):
    pass


class Record(Base):
    __abstract__ = True
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Record):
    __tablename__ = "users"
    email: Mapped[str | None]
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Asset(Record):
    __tablename__ = "assets"
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(default="original")
    object_key: Mapped[str] = mapped_column(unique=True)
    mime: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str]
    state: Mapped[str] = mapped_column(default="pending")


class Job(Record):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("project_id", "idempotency_key"),
        CheckConstraint("status in ('queued','running','succeeded','failed','cancelled')"),
    )
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    idempotency_key: Mapped[str]
    operation: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued", index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    lease_token: Mapped[UUID | None]
    lease_until_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None]


class Project(Record):
    __tablename__ = "projects"
    head_revision_id: Mapped[UUID | None]
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "head_revision_id"],
            ["revisions.project_id", "revisions.id"],
            name="fk_project_head",
            use_alter=True,
        ),
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    mode: Mapped[str]
    language: Mapped[str]
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def status(self) -> str:
        if self.archived_at:
            return "archived"
        if self.job_status in ("queued", "running"):
            return "processing"
        if self.job_status == "failed":
            return "failed"
        return "draft"


# Active jobs take precedence over more recent terminal jobs.
Project.job_status = column_property(
    select(Job.status)
    .where(Job.project_id == Project.id)
    .order_by(Job.status.in_(["running", "queued"]).desc(), Job.created_at.desc(), Job.id.desc())
    .limit(1)
    .correlate_except(Job)
    .scalar_subquery()
)


class Revision(Record):
    __tablename__ = "revisions"
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    version: Mapped[int]
    parent_id: Mapped[UUID | None]
    restored_from_id: Mapped[UUID | None]
    draft: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("project_id", "version"),
        CheckConstraint("version > 0"),
        ForeignKeyConstraint(["project_id", "parent_id"], ["revisions.project_id", "revisions.id"]),
        ForeignKeyConstraint(
            ["project_id", "restored_from_id"], ["revisions.project_id", "revisions.id"]
        ),
    )
