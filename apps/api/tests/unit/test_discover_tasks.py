from hashlib import sha256

import pytest
from app.schemas.discover import DiscoverTurnRequest
from app.tasks import discover
from app.tasks.registration import TaskRegistry
from app.workflows.discover import DiscoverWorkflowError


def test_audio_reader_checks_type_size_and_digest(monkeypatch):
    audio = b"private-audio-bytes"
    monkeypatch.setattr(discover.store, "read", lambda _key: iter((audio[:5], audio[5:])))
    ref = ("private/key", "audio/wav", len(audio), sha256(audio).hexdigest(), "original", "ready")

    assert discover._read_asset(ref) == audio

    unsupported = (
        "private/key",
        "video/mp4",
        len(audio),
        sha256(audio).hexdigest(),
        "original",
        "ready",
    )
    with pytest.raises(DiscoverWorkflowError, match="unavailable"):
        discover._read_asset(unsupported)
    with pytest.raises(DiscoverWorkflowError, match="incomplete"):
        discover._read_asset(
            ("private/key", "audio/wav", len(audio), "0" * 64, "original", "ready")
        )


def test_interview_task_registration_uses_core_allowlist(monkeypatch):
    class Registered:
        def __init__(self, name, fn):
            self.name = name
            self.fn = fn

        def apply_async(self, *, args, queue):
            return args, queue

    class FakeCelery:
        def task(self, *, name, **_options):
            def decorate(fn):
                return Registered(name, fn)

            return decorate

    registry = TaskRegistry()
    monkeypatch.setattr(discover, "feature_tasks", registry)

    discover.register_discover_tasks(FakeCelery())

    binding = registry.resolve("interview")
    assert binding is not None
    assert binding.task.name == "discover.interview"
    assert binding.request is DiscoverTurnRequest
    assert registry.enabled() == ("interview",)
