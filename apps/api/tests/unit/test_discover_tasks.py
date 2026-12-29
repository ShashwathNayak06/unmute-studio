from hashlib import sha256

import pytest

from app.schemas.discover import DiscoverTurnRequest, LocaliseRequest, NarrationRequest
from app.tasks import discover
from app.tasks.multilingual import _ChunkingTranslator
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


def test_discover_task_registration_uses_core_allowlist():
    class Registered:
        def __init__(self, name, fn):
            self.name = name
            self.fn = fn

        def apply_async(self, *, args, queue):
            return args, queue

    class FakeCelery:
        def task(self, *, name, **_options):
            def decorate(fn):
                assert fn.__name__ != "<lambda>"
                return Registered(name, fn)

            return decorate

    registry = TaskRegistry()
    discover.register_discover_tasks(FakeCelery(), registry)

    expected = {
        "interview": ("discover.interview", DiscoverTurnRequest),
        "localise": ("discover.localise", LocaliseRequest),
        "narrate": ("discover.narrate", NarrationRequest),
    }
    assert registry.enabled() == tuple(expected)
    for operation, (task_name, request_type) in expected.items():
        binding = registry.resolve(operation)
        assert binding is not None
        assert binding.task.name == task_name
        assert binding.request is request_type


def test_long_translation_segments_are_chunked_without_losing_word_boundaries():
    class TinyTranslator:
        max_chars = 5

        def localise(self, segments, _source, _target):
            assert all(len(segment) <= self.max_chars for segment in segments)
            return [segment.upper() for segment in segments]

    translator = _ChunkingTranslator(TinyTranslator())
    assert translator.localise(["abc defgh ij"], "en-IN", "hi-IN") == ["ABC DEFGH IJ"]
