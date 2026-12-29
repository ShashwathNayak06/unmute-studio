from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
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
    __table_args__ = (UniqueConstraint("project_id", "id", name="uq_asset_project"),)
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
        UniqueConstraint("project_id", "id", name="uq_project_job"),
        CheckConstraint("progress between 0 and 100", name="ck_job_progress"),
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
    progress: Mapped[int | None]
    request_hash: Mapped[str | None]
    input: Mapped[dict | None] = mapped_column(JSONB)
    result: Mapped[dict | None] = mapped_column(JSONB)
    proposal_id: Mapped[UUID | None] = mapped_column(unique=True)


class Project(Record):
    __tablename__ = "projects"
    head_revision_id: Mapped[UUID | None]
    privacy_settings: Mapped[dict | None] = mapped_column(JSONB)
    privacy_version: Mapped[int] = mapped_column(server_default="0")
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


class Message(Record):
    __tablename__ = "messages"
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    job_id: Mapped[UUID]
    channel: Mapped[str]
    language: Mapped[str] = mapped_column(String(64))
    role: Mapped[str]
    text: Mapped[str]
    plan: Mapped[dict | None] = mapped_column(JSONB)
    draft: Mapped[dict | None] = mapped_column(JSONB)
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "job_id"], ["jobs.project_id", "jobs.id"]),
        UniqueConstraint("job_id", "role"),
        CheckConstraint("role in ('user','assistant')"),
        CheckConstraint("channel in ('director','discover')", name="ck_message_channel"),
        Index("ix_message_history", "project_id", "channel", "created_at", "id"),
    )


class Idea(Record):
    __tablename__ = "ideas"
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    title: Mapped[str] = mapped_column(String(160))
    story: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_idea_version"),
        CheckConstraint("char_length(story) between 1 and 5000", name="ck_idea_story"),
        Index("ix_ideas_project_page", "project_id", "created_at", "id"),
        Index("ix_ideas_page", "created_at", "id", postgresql_where=deleted_at.is_(None)),
    )


class PrivacyReview(Record):
    __tablename__ = "privacy_reviews"
    project_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    settings: Mapped[dict] = mapped_column(JSONB)
    findings: Mapped[list] = mapped_column(JSONB)
    decisions: Mapped[list] = mapped_column(JSONB)
    acknowledged: Mapped[bool]
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "revision_id"], ["revisions.project_id", "revisions.id"]
        ),
        UniqueConstraint("project_id", "revision_id", "id"),
        Index(
            "uq_active_review", "project_id", unique=True, postgresql_where=invalidated_at.is_(None)
        ),
    )


class ContentApproval(Record):
    __tablename__ = "content_approvals"
    project_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    review_id: Mapped[UUID]
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint(
            "project_id", "revision_id", "review_id", "owner_id", "id", name="uq_consent_source"
        ),
        ForeignKeyConstraint(
            ["project_id", "revision_id", "review_id"],
            ["privacy_reviews.project_id", "privacy_reviews.revision_id", "privacy_reviews.id"],
        ),
        Index(
            "uq_active_approval",
            "project_id",
            unique=True,
            postgresql_where=revoked_at.is_(None) & invalidated_at.is_(None),
        ),
    )


class Output(Record):
    __tablename__ = "job_outputs"
    project_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    revision_id: Mapped[UUID]
    review_id: Mapped[UUID]
    approval_id: Mapped[UUID]
    job_id: Mapped[UUID]
    position: Mapped[int] = mapped_column(server_default="1")
    asset_id: Mapped[UUID] = mapped_column(unique=True)
    format: Mapped[str]
    language: Mapped[str]
    sha256: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    manifest: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "revision_id", "review_id", "owner_id", "approval_id"],
            [
                "content_approvals.project_id",
                "content_approvals.revision_id",
                "content_approvals.review_id",
                "content_approvals.owner_id",
                "content_approvals.id",
            ],
        ),
        ForeignKeyConstraint(["project_id", "job_id"], ["jobs.project_id", "jobs.id"]),
        ForeignKeyConstraint(["project_id", "asset_id"], ["assets.project_id", "assets.id"]),
        UniqueConstraint("project_id", "id"),
        UniqueConstraint("job_id", "position", name="uq_output_position"),
        CheckConstraint("size_bytes > 0"),
        Index("ix_outputs_source", "project_id", "approval_id"),
    )


class ExportConsent(Record):
    __tablename__ = "export_consents"
    project_id: Mapped[UUID]
    output_id: Mapped[UUID]
    grant_data: Mapped[dict] = mapped_column(JSONB)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "output_id"], ["job_outputs.project_id", "job_outputs.id"]
        ),
        Index("uq_output_consent", "output_id", unique=True, postgresql_where=revoked_at.is_(None)),
    )


class StyleProfile(Base):
    __tablename__ = "style_profiles"
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    version: Mapped[UUID]
    preferences: Mapped[dict] = mapped_column(JSONB)
