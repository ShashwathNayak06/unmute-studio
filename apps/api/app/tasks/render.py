"""Only committed job IDs cross the broker. Network and codec work run outside locks."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from time import monotonic
from uuid import UUID, uuid4

from app.db.session import Session
from app.media import faceless
from app.models.platform import Asset, Job, Output, Project
from app.schemas.director import AssetRef, Cue, MediaRequest
from app.schemas.exports import MediaResult, Render
from app.services.outputs import MIME, checked_bytes, resolve, source
from app.services.staging import ArtifactWriter, StagedArtifact, StagingDenied, narration_writer
from app.services.storage import store
from app.tasks.leases import LostLease, claim, locked
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from sqlalchemy import select


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def discard(key: str):
    try:
        store.discard(key)
    except BotoCoreError, ClientError, OSError:
        pass  # Reconciliation repeats deletes after interrupted uploads.


def render_job(key: UUID) -> bool:
    token = uuid4()
    deadline = monotonic() + faceless.TIMEOUT
    with Session.begin() as db:
        job = claim(db, key, token, operations=("render",))
        if not job:
            return False
        payload = job.input
        project_id = job.project_id
    scratch = []

    def authorize(db):
        project, row = locked(db, key, token)
        if monotonic() >= deadline:
            raise TimeoutError
        if (
            row.input != payload
            or row.operation != "render"
            or str(project.owner_id) != payload["owner"]
        ):
            raise ValueError("binding")
        draft, approval, n = resolve(db, project, data)
        return row, draft, approval, n

    def tick(progress: int):
        with Session.begin() as db:
            row, *_ = authorize(db)
            row.progress = progress
            row.lease_until_at = datetime.now(UTC) + timedelta(
                seconds=min(45, max(1, deadline - monotonic()))
            )

    try:
        data = Render.model_validate(payload["request"])
        with Session.begin() as db:
            row, draft, approval, n = authorize(db)
            asset = db.get(Asset, n.asset_id) if n and n.asset_id else None
        if data.format == "performance":
            from app.tasks.performance import render

            render(key, authorize, tick, deadline)
            return False
        if data.format == "carousel":
            carousel_output(project_id, key, data, authorize, tick)
            return False
        text = draft["body"]["text"]
        language = draft["language"]
        tick(12)
        preview = None
        duration = None
        synthetic = bool(n and (n.fixture or n.synthetic))
        if n:
            refs = []
            if asset:
                audio = checked_bytes(asset.object_key, asset.sha256, asset.size_bytes)
                refs = [
                    AssetRef(
                        asset_id=asset.id,
                        project_id=project_id,
                        mime=asset.mime,
                        size_bytes=asset.size_bytes,
                        sha256=asset.sha256,
                    )
                ]
            else:
                audio = faceless.sample(n.fixture, language)[1]
            req = MediaRequest(
                job_id=key,
                project_id=project_id,
                operation="faceless",
                sources=refs,
                revision_id=data.revision_id,
                ratio=data.aspect_ratio,
                template_id=data.template_id,
                captions=n.captions,
            )
            final, preview, duration = faceless.render(
                req, audio, text=text, language=language, fixture=synthetic, tick=tick
            )
            if duration != n.duration_ms:
                raise ValueError("duration")
        else:
            final = text.encode("utf-8")
        tick(80)
        if not 0 < len(final) <= faceless.LIMIT:
            raise ValueError("size")
        result = MediaResult(
            outputs=[
                StagedArtifact(str(uuid4()), MIME[data.format], len(final), digest(final), duration)
            ]
        )
        (item,) = result.outputs
        stage = f"staging/{project_id}/{key}/{UUID(item.staging_handle)}"
        scratch.append(stage)
        store.put(stage, BytesIO(final))
        staged = checked_bytes(stage, item.sha256, item.size_bytes)
        if data.format == "text" and staged.decode() != text:
            raise ValueError("text")
        tick(90)
        manifest = dict(
            verified=True,
            fixture=synthetic,
            duration_ms=duration,
            ratio=data.aspect_ratio if n else None,
            template_id=data.template_id if n else None,
            narration_asset_id=str(n.asset_id) if asset else None,
        )

        def recheck(db):
            row, _, approval, _ = authorize(db)
            return row, approval

        tick(94)
        _promote(project_id, key, item, staged, preview, manifest, data.format, language, recheck)
        return False
    except LostLease:
        return False
    except Exception as exc:
        import logging
        import traceback

        frame = traceback.extract_tb(exc.__traceback__)[-1]
        logging.getLogger(__name__).warning(
            "Render failed %s in %s at line %d", type(exc).__name__, frame.name, frame.lineno
        )
        retry = isinstance(exc, (BotoCoreError, ClientError, OSError)) and not isinstance(
            exc, TimeoutError
        )
        try:
            with Session.begin() as db:
                _, row = locked(db, key, token)
                retry = retry and row.attempts < 3
                row.status = "queued" if retry else "failed"
                row.error_code = (
                    None
                    if retry
                    else ("approval_changed" if isinstance(exc, HTTPException) else "render_failed")
                )
                row.lease_token = row.lease_until_at = None
                return retry
        except LostLease:
            return False
    finally:
        for path in scratch:
            discard(path)


def _promote(
    project_id: UUID,
    key: UUID,
    item: StagedArtifact,
    staged: bytes,
    preview: bytes | None,
    manifest: dict,
    kind: str,
    language: str,
    recheck: Callable,
) -> UUID:
    """Only internal callers holding verified bytes and a lease-checking transaction."""
    permanent = []
    try:
        aid = uuid4()
        target = f"outputs/{project_id}/{key}/{aid}"
        permanent.append(target)
        store.put(target, BytesIO(staged))
        checked_bytes(target, item.sha256, item.size_bytes)
        if preview:
            permanent.append(target + ".preview")
            store.put(target + ".preview", BytesIO(preview))
            manifest.update(preview_sha256=digest(preview), preview_size=len(preview))
            checked_bytes(target + ".preview", digest(preview), len(preview))

        with Session.begin() as db:
            row, approval = recheck(db)
            if (
                row.id != key
                or row.project_id != project_id
                or row.lease_until_at <= datetime.now(UTC)
            ):
                raise LostLease
            db.add(
                Asset(
                    id=aid,
                    project_id=project_id,
                    kind="derived",
                    object_key=target,
                    mime=item.mime,
                    size_bytes=item.size_bytes,
                    sha256=item.sha256,
                    state="ready",
                )
            )
            db.flush()
            db.add(
                Output(
                    project_id=project_id,
                    owner_id=approval.owner_id,
                    revision_id=approval.revision_id,
                    approval_id=approval.id,
                    review_id=approval.review_id,
                    job_id=key,
                    asset_id=aid,
                    format=kind,
                    language=language,
                    sha256=item.sha256,
                    size_bytes=item.size_bytes,
                    manifest=manifest,
                )
            )
            db.flush()
            if row.lease_until_at <= datetime.now(UTC):
                raise LostLease
            row.result = {
                "revision_id": str(approval.revision_id),
                "asset_ids": [str(aid)],
                "warnings": ["DEV FIXTURE"] if manifest["fixture"] else [],
            }
            row.status, row.progress = "succeeded", 100
            row.lease_token = row.lease_until_at = None
        permanent.clear()
        return aid
    finally:
        if permanent:
            # A lost commit acknowledgement must never delete a registered object.
            with Session() as db:
                if not db.scalar(select(Asset.id).where(Asset.object_key == permanent[0])):
                    for path in permanent:
                        discard(path)


def reconcile():
    cutoff = datetime.now(UTC) - timedelta(hours=1)
    for prefix in ("outputs/", "staging/"):
        for page in store.client.get_paginator("list_objects_v2").paginate(
            Bucket=store.bucket, Prefix=prefix
        ):
            for obj in page.get("Contents", []):
                if obj["LastModified"] >= cutoff:
                    continue
                key = obj["Key"]
                parts = key.removesuffix(".preview").split("/")
                if len(parts) != 4:
                    continue
                try:
                    p, j, _ = map(UUID, parts[1:])
                except ValueError:
                    continue
                with Session() as db:
                    job = db.get(Job, j)
                    if not job or job.project_id != p or job.status in ("queued", "running"):
                        continue
                    if not db.scalar(
                        select(Asset.id).where(Asset.object_key == key.removesuffix(".preview"))
                    ):
                        discard(key)


@contextmanager
def narration_output(
    *,
    owner_id: UUID,
    project_id: UUID,
    job_id: UUID,
    lease_token: UUID,
    approved: Callable[[UUID, UUID], bool],
    fixture: bool = False,
) -> Iterator[tuple[ArtifactWriter, Callable]]:
    """Core-only producer boundary. Only pass the scoped writer to a future provider."""
    issued = set()

    def recheck(db):
        project, job = locked(db, job_id, lease_token)
        if (
            project.id != project_id
            or project.owner_id != owner_id
            or job.operation != "narrate"
            or job.input.get("owner") != str(owner_id)
            or not approved(job_id, project.head_revision_id)
        ):
            raise StagingDenied
        _, approval = source(
            db, project, UUID(job.input["revision_id"]), UUID(job.input["approval_id"])
        )
        return job, approval

    with narration_writer(
        owner_id=owner_id,
        project_id=project_id,
        job_id=job_id,
        lease_token=lease_token,
        approved=approved,
    ) as writer:

        class Scoped:
            def stage(
                self, *, project_id: UUID, data: bytes, mime: str, filename_hint: str
            ) -> StagedArtifact:
                result = writer.stage(
                    project_id=project_id, data=data, mime=mime, filename_hint=filename_hint
                )
                issued.add(result)
                return result

        def promote(item: StagedArtifact, *, language: str, captions: list[Cue]) -> UUID:
            if item not in issued:
                raise StagingDenied
            if item.mime != "audio/wav" or not 0 < item.size_bytes <= faceless.LIMIT:
                raise StagingDenied
            with Session.begin() as db:
                job, approval = recheck(db)
                draft, _ = source(
                    db, db.get(Project, project_id), approval.revision_id, approval.id
                )
                if draft["language"] != language:
                    raise StagingDenied
            data = checked_bytes(
                f"staging/{project_id}/{job_id}/{UUID(item.staging_handle)}",
                item.sha256,
                item.size_bytes,
            )
            duration = faceless.check_audio(data)
            faceless.validate_cues(captions, draft["body"]["text"], language, duration)
            clean = faceless.clean_pcm(data)
            artifact = StagedArtifact(
                item.staging_handle, "audio/wav", len(clean), digest(clean), duration
            )
            return _promote(
                project_id,
                job_id,
                artifact,
                clean,
                faceless.clean_pcm(clean, preview=True),
                dict(
                    verified=True,
                    fixture=fixture,
                    duration_ms=duration,
                    captions=[cue.model_dump() for cue in captions],
                ),
                "narration",
                language,
                recheck,
            )

        try:
            yield Scoped(), promote
        finally:
            issued.clear()


def carousel_output(project_id, key, data, authorize, tick):
    from app.media.carousel import CarouselRequest, render_carousel
    from app.schemas.express_drafts import CarouselDraft
    from PIL import Image

    def approved(request):
        tick(32)
        with Session.begin() as db:
            _, draft, _, _ = authorize(db)
            return CarouselDraft(
                language=draft["language"], body={"slides": draft["body"]["text"].split("\n\n")}
            )

    images = []

    class Batch:
        def stage(self, *, project_id, data, mime, filename_hint):
            if mime != "image/png" or len(data) > 8000000:
                raise ValueError
            with Image.open(BytesIO(data)) as im:
                if im.format != "PNG" or im.size != (1080, 1080):
                    raise ValueError
                im.load()
            aid = uuid4()
            images.append((aid, data))
            return StagedArtifact(str(aid), mime, len(data), digest(data))

    req = CarouselRequest(
        project_id=project_id,
        job_id=key,
        revision_id=data.revision_id,
        operation="carousel",
        ratio="1:1",
        template_id="minimal",
        sources=[],
    )
    render_carousel(req, approved=approved, writer=Batch())
    paths = []
    try:
        ids = [str(a) for a, _ in images]
        assets = []
        for i, (aid, blob) in enumerate(images):
            tick(50 + 4 * i)
            path = f"outputs/{project_id}/{key}/{aid}"
            paths.append(path)
            store.put(path, BytesIO(blob))
            checked_bytes(path, digest(blob), len(blob))
            assets.append(
                Asset(
                    id=aid,
                    project_id=project_id,
                    kind="derived",
                    object_key=path,
                    mime="image/png",
                    size_bytes=len(blob),
                    sha256=digest(blob),
                    state="ready",
                )
            )
        with Session.begin() as db:
            row, draft, approval, _ = authorize(db)
            if len(ids) != len(draft["body"]["text"].split("\n\n")):
                raise ValueError
            db.add_all(assets)
            db.flush()
            for i, a in enumerate(assets, 1):
                db.add(
                    Output(
                        project_id=project_id,
                        owner_id=approval.owner_id,
                        revision_id=data.revision_id,
                        approval_id=approval.id,
                        review_id=approval.review_id,
                        job_id=key,
                        asset_id=a.id,
                        format="carousel",
                        position=i,
                        language=draft["language"],
                        sha256=a.sha256,
                        size_bytes=a.size_bytes,
                        manifest=dict(
                            ordered_assets=ids,
                            verified=True,
                            fixture=False,
                            duration_ms=None,
                            ratio="1:1",
                            template_id="minimal",
                        ),
                    )
                )
            db.flush()
            if row.lease_until_at <= datetime.now(UTC):
                raise LostLease
            row.result = dict(asset_ids=ids, revision_id=str(data.revision_id))
            row.status, row.progress = "succeeded", 100
            row.lease_token = row.lease_until_at = None
        paths.clear()
    finally:
        if paths:
            with Session() as db:
                if not db.scalar(select(Asset.id).where(Asset.object_key == paths[0])):
                    for path in paths:
                        discard(path)
