from io import BytesIO
from uuid import uuid4

import pytest
from app.media.audio import AudioAnalysis
from app.media.performance import RenderResult
from app.media.probe import ProbeInfo, StreamInfo
from app.media.sync import SyncResult
from app.workflows.perform import PerformError, PerformRequest, run_performance


class JobPort:
    def __init__(self, active=True):
        self.active = active
        self.updates = []

    def check_active(self, job_id, lease_token):
        return self.active

    def progress(self, job_id, lease_token, percent, message_code):
        self.updates.append((percent, message_code))


class AssetPort:
    def __init__(self, reject=False):
        self.reject = reject

    def read_owned_asset(self, project_id, asset_id):
        if self.reject:
            raise PermissionError
        return "audio/wav", BytesIO(b"private original")


class ArtifactPort:
    def __init__(self, accepted=True):
        self.accepted = accepted
        self.discarded = []

    def stage_private(self, job_id, project_id, file_path, media_type):
        from app.workflows.perform import StagedArtifact

        return StagedArtifact(uuid4(), media_type, "a" * 64, file_path.stat().st_size)

    def promote_if_current(self, job_id, lease_token, artifact):
        return self.accepted

    def discard(self, artifact):
        self.discarded.append(artifact)


def test_perform_workflow_denies_foreign_asset_before_processing():
    job_id, project_id, asset_id, lease = uuid4(), uuid4(), uuid4(), uuid4()
    jobs, artifacts = JobPort(), ArtifactPort()
    request = PerformRequest(job_id, project_id, (), (asset_id,), False, None, "9:16", 0, None)
    with pytest.raises(PerformError, match="asset_not_found"):
        run_performance(
            request,
            lease_token=lease,
            assets=AssetPort(reject=True),
            jobs=jobs,
            artifacts=artifacts,
        )
    assert not artifacts.discarded


def test_perform_workflow_rejects_cancelled_job_before_asset_read():
    job_id, project_id, asset_id, lease = uuid4(), uuid4(), uuid4(), uuid4()
    jobs = JobPort(active=False)
    request = PerformRequest(job_id, project_id, (), (asset_id,), False, None, "9:16", 0, None)
    with pytest.raises(PerformError, match="job_cancelled_or_stale"):
        run_performance(
            request, lease_token=lease, assets=AssetPort(), jobs=jobs, artifacts=ArtifactPort()
        )


def test_perform_workflow_discards_output_when_job_loses_promotion_race(monkeypatch):
    asset_id, lease = uuid4(), uuid4()
    jobs, artifacts = JobPort(), ArtifactPort(accepted=False)
    info = ProbeInfo(
        "wav",
        2.0,
        (StreamInfo(0, "audio", "pcm_s16le", 2.0, "1/16000", sample_rate_hz=16000, channels=1),),
        True,
        False,
    )
    monkeypatch.setattr("app.workflows.perform.probe_file", lambda path: info)
    monkeypatch.setattr(
        "app.workflows.perform.analyze_audio",
        lambda path: AudioAnalysis(2000, 16000, 1, -20.0, -1.0, 0, (), -45.0, ()),
    )
    monkeypatch.setattr(
        "app.workflows.perform.align_audio",
        lambda *args, **kwargs: SyncResult(0, "high", None, None, 0, (), None, 0),
    )

    def render(request, **kwargs):
        request.output_path.write_bytes(b"rendered mp4")
        return RenderResult(request.output_path, info, "b" * 64, ())

    monkeypatch.setattr("app.workflows.perform.render_performance", render)
    request = PerformRequest(uuid4(), uuid4(), (), (asset_id,), False, None, "9:16", 0, None)
    with pytest.raises(PerformError, match="job_cancelled_or_stale"):
        run_performance(
            request, lease_token=lease, assets=AssetPort(), jobs=jobs, artifacts=artifacts
        )
    assert len(artifacts.discarded) == 1
