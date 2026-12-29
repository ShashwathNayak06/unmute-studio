"""Job-ID-only bindings for authenticated feature work."""

import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from app.db.session import Session
from app.media.audio import extract_wav
from app.media.probe import probe_file
from app.models.platform import Asset, Job, Revision, User
from app.repositories.access import owned
from app.repositories.profiles import Profiles
from app.repositories.revisions import append
from app.schemas.express_drafts import DraftInput, IdeaDraftInput
from app.schemas.express_transcripts import TranscriptInput
from app.schemas.revisions import TextDraft
from app.services.express_ideas import reviewed_story, scoped_ideas
from app.services.express_runtime import run_draft, run_transcription
from app.services.outputs import checked_bytes
from app.services.personality import Personality
from app.tasks.express import InspectedSpeech
from app.tasks.express_drafts import DraftWork
from app.tasks.leases import LostLease, claim, locked
from fastapi import HTTPException
from sqlalchemy import select

OPS = ("inspect", "transcribe", "express", "performance")


class Creation:
    def __init__(self, db):
        self.db = db

    def enqueue_transcript(self, **kwargs):
        return self.submit("transcribe", **kwargs)

    def enqueue_draft(self, **kwargs):
        return self.submit("express", **kwargs)

    def submit(
        self, operation, *, actor_id, project_id, payload, idempotency_key, idea_version=None
    ):
        from app.tasks.worker import dispatch_creation

        db = self.db
        project = owned(db, actor_id, project_id, lock=True)
        if operation != "inspect" and project.mode != (
            "perform" if operation == "performance" else "express"
        ):
            raise HTTPException(404, "not_found")
        data = dict(
            owner=str(actor_id), request=payload.model_dump(mode="json"), idea_version=idea_version
        )
        digest = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        old = db.scalar(
            select(Job).where(Job.project_id == project_id, Job.idempotency_key == idempotency_key)
        )
        if old:
            if old.operation != operation or old.request_hash != digest:
                raise HTTPException(409, "key_conflict")
            return old
        if operation == "inspect":
            asset = original(db, project_id, payload.asset_id)
            if not asset.mime.startswith(("audio/", "video/")):
                raise HTTPException(415, "unsupported_media")
        if operation == "express" and project.head_revision_id != (
            payload.turn.base_revision_id if isinstance(payload, DraftInput) else None
        ):
            raise HTTPException(409, "stale_revision")
        if operation == "performance" and project.head_revision_id != payload.parent_id:
            raise HTTPException(409, "stale_revision")
        for aid in (
            [t.asset_id for t in payload.tracks]
            if operation == "performance"
            else [payload.asset_id]
            if hasattr(payload, "asset_id")
            else []
        ):
            original(db, project_id, aid)
        row = Job(
            project_id=project_id,
            operation=operation,
            idempotency_key=idempotency_key,
            input=data,
            request_hash=digest,
            progress=0,
        )
        db.add(row)
        db.commit()
        dispatch_creation(row)
        return row


def original(db, p, aid):
    asset = db.get(Asset, aid)
    if not asset or asset.project_id != p or asset.kind != "original" or asset.state == "rejected":
        raise HTTPException(404, "not_found")
    return asset


def finish(row, result):
    row.status, row.result, row.progress = "succeeded", result, 100
    row.lease_token = row.lease_until_at = None


class Work:
    def __init__(self, key, token, row):
        self.key, self.token, self.data, self.p = key, token, row.input, row.project_id
        self.uid = UUID(self.data["owner"])
        self.req = self.data["request"]

    def check(self, db):
        project, row = locked(db, self.key, self.token)
        if (
            project.archived_at
            or project.owner_id != self.uid
            or db.get(User, self.uid).disabled_at
            or self.data != row.input
        ):
            raise LostLease
        return project, row

    def active(self, key):
        with Session.begin() as db:
            self.check(db)
        return key == self.key

    def progress(self, key, token, value, stage):
        with Session.begin() as db:
            _, row = self.check(db)
            row.progress = min(value, 98)
            row.lease_until_at = datetime.now(UTC) + timedelta(seconds=120)

    def check_active(self, key, token):
        return token == self.token and self.active(key)

    def claim(self, key):
        with Session.begin() as db:
            project, _ = self.check(db)
            prev = db.get(Revision, project.head_revision_id) if project.head_revision_id else None
            payload = (IdeaDraftInput if "idea_id" in self.req else DraftInput).model_validate(
                self.req
            )
            return DraftWork(
                self.uid,
                self.p,
                payload,
                project.head_revision_id,
                prev.draft["body"]["text"] if prev and prev.draft else None,
                self.data["idea_version"],
            )

    @contextmanager
    def open_speech(self, key):
        with Session.begin() as db:
            self.check(db)
            asset = original(db, self.p, UUID(self.req["asset_id"]))
            if asset.state != "ready":
                raise ValueError
        with speech(asset) as (stream, duration):
            yield InspectedSpeech(
                self.p, TranscriptInput.model_validate(self.req), duration, "audio/wav", stream
            )

    def complete(self, key, work, post, flags=None, profile_version=None):
        with Session.begin() as db:
            _, row = self.check(db)
            if row.operation == "transcribe":
                finish(row, dict(transcript=post))
                return
            db.get(User, self.uid, with_for_update=True)
            if (
                profile_version
                and Personality(Profiles(db)).generation_snapshot(self.uid)[1] != profile_version
            ):
                raise HTTPException(409, "consent_conflict")
            if isinstance(work.request, IdeaDraftInput):
                from app.models.platform import Idea

                db.get(Idea, work.request.idea_id, with_for_update=True)
                reviewed_story(
                    scoped_ideas(db, self.uid), self.uid, self.p, work.request, work.idea_version
                )
            value = post.body
            text = (
                "\n\n".join(value.slides)
                if post.format == "carousel"
                else value.script
                if post.format == "faceless"
                else value.text
            )
            draft = TextDraft(
                format=post.format, language=post.language, body=dict(text=text), asset_ids=[]
            )
            rev = append(db, self.uid, self.p, work.head_id, draft, commit=False)
            finish(
                row,
                dict(revision_id=str(rev.id), flags=[f.model_dump() for f in flags], warnings=[]),
            )


@contextmanager
def speech(asset):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "source.media"
        path.write_bytes(checked_bytes(asset.object_key, asset.sha256, asset.size_bytes))
        # Browser MediaRecorder WebM often lacks container duration. Measure decoded PCM.
        wav = extract_wav(path, Path(tmp) / "speech.wav")
        duration = round(probe_file(wav).duration_seconds * 1000)
        if not 0 < duration <= 30000:
            raise ValueError
        with wav.open("rb") as stream:
            yield stream, duration


def run_creation(key):
    token = uuid4()
    with Session.begin() as db:
        row = claim(db, key, token, operations=OPS)
        if not row:
            return
        work = Work(key, token, row)
    try:
        work.progress(key, token, 8, "starting")
        if row.operation == "inspect":
            with Session.begin() as db:
                work.check(db)
                asset = original(db, work.p, UUID(work.req["asset_id"]))
            with speech(asset):
                with Session.begin() as db:
                    _, job = work.check(db)
                    original(db, work.p, asset.id).state = "ready"
                    finish(job, dict(asset_ids=[str(asset.id)]))
        elif row.operation == "transcribe":
            run_transcription(key, jobs=work)
        elif row.operation == "express":
            with Session() as db:
                run_draft(
                    key,
                    jobs=work,
                    personality=Personality(Profiles(db)),
                    ideas=scoped_ideas(db, work.uid),
                )
        else:
            from app.tasks.performance import process

            process(work)
    except Exception as exc:
        try:
            with Session.begin() as db:
                _, row = locked(db, key, token)
                row.status = "failed"
                row.error_code = (
                    exc.detail
                    if isinstance(exc, HTTPException)
                    else getattr(exc, "code", "processing_failed")
                    if isinstance(getattr(exc, "code", None), str)
                    else "processing_failed"
                )
                row.lease_token = row.lease_until_at = None
        except LostLease:
            pass
