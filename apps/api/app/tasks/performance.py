"""Bind the Perform workflow to private assets and a single worker lease."""

from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID, uuid4

from app.db.session import Session
from app.media.audio import extract_wav
from app.media.captions import transcribe_speech
from app.media.faceless import LIMIT, run
from app.media.performance import RenderRequest, render_performance
from app.media.probe import probe_file
from app.models.platform import Asset, Job
from app.providers.sarvam.stt import SaarasSTT
from app.schemas.performance import Performance, Review
from app.services.express_runtime import provider
from app.services.outputs import checked_bytes
from app.services.staging import StagedArtifact as Verified
from app.services.storage import store
from app.tasks.creation import finish, original
from app.tasks.leases import LostLease
from app.tasks.render import _promote, digest, discard
from app.workflows.perform import PerformRequest, StagedArtifact, run_performance
from fastapi import HTTPException
from sqlalchemy import select


class Ports:
    def __init__(self, work):
        self.work = work
        self.blob = None

    def read_owned_asset(self, project_id, asset_id):
        with Session.begin() as db:
            project, _ = self.work.check(db)
            if project_id != project.id:
                raise LostLease
            a = original(db, project_id, asset_id)
        return a.mime, BytesIO(checked_bytes(a.object_key, a.sha256, a.size_bytes))

    def stage_private(self, job_id, project_id, file_path, media_type):
        if file_path.stat().st_size > LIMIT:
            raise ValueError
        self.duration = round(probe_file(file_path).duration_seconds * 1000)
        self.blob = file_path.read_bytes()
        return StagedArtifact(uuid4(), media_type, digest(self.blob), len(self.blob))

    def promote_if_current(self, key, token, artifact):
        return self.work.check_active(key, token)

    def discard(self, artifact):
        self.blob = None


def proxy(path, tick, deadline):
    run(
        path.parent,
        [
            "ffmpeg",
            "-cpucount",
            "2",
            "-v",
            "error",
            "-i",
            path.name,
            "-vf",
            "scale=480:-2",
            "-threads",
            "2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-map_metadata",
            "-1",
            "proxy.mp4",
        ],
        tick,
        90,
        deadline,
    )
    return (path.parent / "proxy.mp4").read_bytes()


def process(work):
    req = Performance.model_validate(work.req)
    ports = Ports(work)
    videos = tuple(t.asset_id for t in req.tracks if t.role == "video")
    audio = tuple(t.asset_id for t in req.tracks if t.role != "video")
    task = PerformRequest(
        work.key,
        work.p,
        videos,
        audio,
        req.enhance,
        req.offset_ms,
        req.aspect_ratio,
        req.start_ms,
        req.end_ms,
    )
    result = run_performance(task, lease_token=work.token, assets=ports, jobs=work, artifacts=ports)
    if not result.preview:
        raise HTTPException(409, "manual_offset_required")
    staged = result.preview
    warnings = list(result.warnings)
    info = dict(
        settings=work.req,
        duration_ms=ports.duration,
        sync=result.synchronization.confidence if result.synchronization else "embedded",
        offset_ms=result.synchronization.applied_offset_ms
        if result.synchronization
        else req.offset_ms or 0,
    )
    with TemporaryDirectory() as root:
        path = Path(root) / "mix.mp4"
        path.write_bytes(ports.blob)
        if req.transcribe:
            try:
                if ports.duration > 30000:
                    raise ValueError
                with (
                    provider() as client,
                    extract_wav(path, path.with_suffix(".wav")).open("rb") as stream,
                ):
                    info["transcript"] = asdict(
                        transcribe_speech(
                            SaarasSTT(client), stream, "audio/wav", ports.duration, req.language
                        )
                    )
            except Exception:
                warnings.append("transcription_unavailable")
        small = proxy(
            path, lambda n: work.progress(work.key, work.token, n, "preview"), monotonic() + 60
        )
    info.update(preview_hash=digest(small), preview_size=len(small))
    key = f"outputs/{work.p}/{work.key}/{staged.asset_id}"
    try:
        for suffix, data in [("", ports.blob), (".preview", small)]:
            store.put(key + suffix, BytesIO(data))
            checked_bytes(key + suffix, digest(data), len(data))
        with Session.begin() as db:
            project, row = work.check(db)
            if project.head_revision_id != req.parent_id:
                raise HTTPException(409, "stale_revision")
            for track in req.tracks:
                original(db, work.p, track.asset_id).state = "ready"
            db.add(
                Asset(
                    id=staged.asset_id,
                    project_id=work.p,
                    object_key=key,
                    kind="derived",
                    mime="video/mp4",
                    state="ready",
                    sha256=staged.sha256,
                    size_bytes=staged.size_bytes,
                )
            )
            finish(row, dict(asset_ids=[str(staged.asset_id)], performance=info, warnings=warnings))
    except Exception:
        with Session() as db:
            if not db.get(Asset, staged.asset_id):
                discard(key)
                discard(key + ".preview")
        raise


def preview_bytes(db, row, small=False):
    a = db.get(Asset, UUID(row.result["asset_ids"][0]))
    info = row.result["performance"]
    if (
        not a
        or a.kind != "derived"
        or a.project_id != row.project_id
        or a.object_key != f"outputs/{row.project_id}/{row.id}/{a.id}"
    ):
        raise HTTPException(409, "invalid_manifest")
    if small:
        return checked_bytes(a.object_key + ".preview", info["preview_hash"], info["preview_size"])
    return checked_bytes(a.object_key, a.sha256, a.size_bytes)


def summary(row, review):
    info = row.result["performance"]
    req = Performance.model_validate(row.input["request"])
    lines = [
        f"Performance · {req.aspect_ratio} · {info['duration_ms']} ms",
        f"Enhancement {'on' if req.enhance else 'off'} · offset {info['offset_ms']} ms · trim {req.start_ms}–{req.end_ms or 'end'}",
        ", ".join(t.role for t in req.tracks),
    ]
    lines.extend(f"{cue.start_ms}–{cue.end_ms} ms · {cue.text}" for cue in review.captions)
    return "\n".join(lines)


def render(key, authorize, tick, deadline):
    with Session.begin() as db:
        job, draft, approval, _ = authorize(db)
        row = db.scalar(
            select(Job).where(
                Job.project_id == job.project_id,
                Job.operation == "performance",
                Job.status == "succeeded",
                Job.result["revision_id"].astext == str(approval.revision_id),
            )
        )
        if not row or draft["format"] != "performance":
            raise ValueError
        review = Review.model_validate(row.result["performance"]["review"])
        if draft["body"]["text"] != summary(row, review):
            raise ValueError
        ratio = row.input["request"]["aspect_ratio"]
        data = preview_bytes(db, row)

    def recheck(db):
        row, _, approval, _ = authorize(db)
        return row, approval

    with TemporaryDirectory() as root:
        src = Path(root) / "mix.mp4"
        src.write_bytes(data)
        tick(35)
        result = render_performance(
            RenderRequest(
                (src,),
                (),
                Path(root) / "out.mp4",
                aspect_ratio=ratio,
                captions=tuple(review.captions),
            ),
            timeout_seconds=100,
            checkpoint=lambda: tick(60),
        )
        tick(85)
        if result.output_path.stat().st_size > LIMIT:
            raise ValueError
        proxy_data = proxy(result.output_path, tick, deadline)
        blob = result.output_path.read_bytes()
        item = Verified(str(uuid4()), "video/mp4", len(blob), result.sha256)
        manifest = dict(
            verified=True,
            fixture=False,
            ratio=ratio,
            duration_ms=round(result.probe.duration_seconds * 1000),
            template_id="performance",
            preview_job_id=str(row.id),
        )
        _promote(
            job.project_id,
            key,
            item,
            blob,
            proxy_data,
            manifest,
            "performance",
            draft["language"],
            recheck,
        )
