"""Offline unit tests for Discover workflow, Idea Bank and Multilingual services."""

import io
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from app.providers.sarvam.client import ProviderError
from app.services.ideas import IdeaRecord, IdeaService, IdeaServiceError, ProjectSummary
from app.services.multilingual import (
    ApprovedRevision,
    MultilingualError,
    MultilingualService,
    Segment,
    StagedArtifact,
    build_cue_texts,
)
from app.workflows.discover import (
    DiscoverTurnInput,
    DiscoverWorkflow,
    DiscoverWorkflowError,
    InterviewMessage,
)

OWNER_A = UUID("00000000-0000-0000-0000-000000000001")
OWNER_B = UUID("00000000-0000-0000-0000-000000000002")
NOW = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# In-memory test doubles (DEV FIXTURE)
# ---------------------------------------------------------------------------


class _FakeTranslator:
    def __init__(self, mapping: dict[tuple[str, str], str] | None = None, drop_one: bool = False):
        self.mapping = mapping or {}
        self.drop_one = drop_one
        self.calls: list[tuple[list[str], str, str]] = []

    def localise(self, segments: list[str], source: str, target: str) -> list[str]:
        self.calls.append((segments, source, target))
        if self.drop_one:
            return segments[:-1]
        return [self.mapping.get((seg, target), f"[{target}] {seg}") for seg in segments]


class _FakeNarrator:
    def __init__(self, *, duration_ms: int | None = 2500, fail: bool = False):
        self.duration_ms = duration_ms
        self.fail = fail
        self.calls: list[tuple[str, str, str]] = []

    def narrate(self, text: str, language: str, voice: str) -> dict:
        self.calls.append((text, language, voice))
        if self.fail:
            raise ProviderError("provider_unavailable")
        return {
            "audio_bytes": b"RIFFfakewav",
            "mime": "audio/wav",
            "size_bytes": 11,
            "sha256": "abc123",
            "duration_ms": self.duration_ms,
            "language": language,
            "voice": voice,
            "model": "bulbul:v3",
            "request_id": "req-tts-fixture",
            "chunk_count": 1,
            "warnings": [],
        }


class _FakeWriter:
    def __init__(self):
        self.staged: list[tuple[UUID, bytes, str, str]] = []

    def stage(
        self, *, project_id: UUID, data: bytes, mime: str, filename_hint: str
    ) -> StagedArtifact:
        self.staged.append((project_id, data, mime, filename_hint))
        return StagedArtifact(
            staging_handle=f"stage-{len(self.staged)}",
            mime=mime,
            size_bytes=len(data),
            sha256="abc123",
            duration_ms=None,
        )


class _InMemoryIdeaRepo:
    def __init__(self):
        self.items: dict[UUID, IdeaRecord] = {}

    def create(self, *, owner_id, project_id, title, story, language) -> IdeaRecord:
        record = IdeaRecord(
            id=uuid4(),
            owner_id=owner_id,
            project_id=project_id,
            title=title,
            story=story,
            language=language,
            version=1,
            created_at=NOW,
            updated_at=NOW,
        )
        self.items[record.id] = record
        return record

    def list_for_owner(self, *, owner_id, limit, cursor):
        rows = [i for i in self.items.values() if i.owner_id == owner_id]
        return rows[:limit], None

    def get(self, idea_id):
        return self.items.get(idea_id)

    def update(self, *, idea_id, expected_version, title, story):
        current = self.items.get(idea_id)
        if current is None or current.version != expected_version:
            return None
        updated = IdeaRecord(
            id=current.id,
            owner_id=current.owner_id,
            project_id=current.project_id,
            title=title,
            story=story,
            language=current.language,
            version=current.version + 1,
            created_at=current.created_at,
            updated_at=NOW,
            source_archived=current.source_archived,
        )
        self.items[idea_id] = updated
        return updated

    def delete(self, *, idea_id, owner_id):
        current = self.items.get(idea_id)
        if current is None or current.owner_id != owner_id:
            return False
        del self.items[idea_id]
        return True


class _InMemoryProjects:
    def __init__(self, projects: dict[UUID, ProjectSummary]):
        self.projects = projects

    def get_project(self, project_id: UUID):
        return self.projects.get(project_id)


# ---------------------------------------------------------------------------
# MultilingualService tests
# ---------------------------------------------------------------------------


def _make_revision(*, owner_id: UUID = OWNER_A, approved: bool = True) -> ApprovedRevision:
    return ApprovedRevision(
        revision_id=uuid4(),
        project_id=uuid4(),
        owner_id=owner_id,
        language="en-IN",
        segments=(Segment("seg-1", "Hello Asha."), Segment("seg-2", "12 cakes baked.")),
        content_approved_at=NOW if approved else None,
    )


def test_multilingual_localise_multi_preserves_segment_ids_and_requires_approval():
    service = MultilingualService(_FakeTranslator(), _FakeNarrator())
    rev = _make_revision(approved=True)

    drafts = service.localise_multi(
        rev, actor_id=OWNER_A, target_languages=["hi-IN", "kn-IN", "HI-IN"]
    )
    assert [d.target_language for d in drafts] == ["hi-IN", "kn-IN"]
    for draft in drafts:
        assert draft.requires_approval is True
        assert [s.segment_id for s in draft.segments] == ["seg-1", "seg-2"]
    assert build_cue_texts(drafts[0])[0]["segment_id"] == "seg-1"


def test_multilingual_enforces_approval_owner_and_segment_count():
    rev = _make_revision(approved=False)
    service = MultilingualService(_FakeTranslator(), _FakeNarrator())

    with pytest.raises(MultilingualError, match="Approve"):
        service.localise_revision(rev, actor_id=OWNER_A, target_language="hi-IN")
    with pytest.raises(MultilingualError, match="accessible"):
        service.localise_revision(rev, actor_id=OWNER_B, target_language="hi-IN")

    bad_service = MultilingualService(_FakeTranslator(drop_one=True), _FakeNarrator())
    with pytest.raises(MultilingualError, match="segment count"):
        bad_service.localise_revision(
            _make_revision(approved=True), actor_id=OWNER_A, target_language="hi-IN"
        )


def test_multilingual_narrate_stages_audio_and_warns_on_missing_timing():
    rev = _make_revision(approved=True)
    writer = _FakeWriter()
    service = MultilingualService(_FakeTranslator(), _FakeNarrator(duration_ms=None))

    outcome = service.narrate_revision(
        rev,
        actor_id=OWNER_A,
        voice="shubh",
        writer=writer,
        expected_revision_id=rev.revision_id,
    )
    assert len(writer.staged) == 1
    assert outcome.artifact.staging_handle == "stage-1"
    assert outcome.artifact.duration_ms is None
    assert "duration_unavailable" in outcome.warnings

    with pytest.raises(MultilingualError, match="changed"):
        service.narrate_revision(
            rev,
            actor_id=OWNER_A,
            voice="shubh",
            writer=writer,
            expected_revision_id=uuid4(),
        )


# ---------------------------------------------------------------------------
# IdeaService tests
# ---------------------------------------------------------------------------


def test_ideas_crud_concurrency_and_express_handoff():
    discover_id, express_id, foreign_id = uuid4(), uuid4(), uuid4()
    archived_id = uuid4()
    repo = _InMemoryIdeaRepo()
    projects = _InMemoryProjects(
        {
            discover_id: ProjectSummary(discover_id, OWNER_A, "discover", "kn-IN"),
            express_id: ProjectSummary(express_id, OWNER_A, "express", "kn-IN"),
            foreign_id: ProjectSummary(foreign_id, OWNER_B, "express", "kn-IN"),
            archived_id: ProjectSummary(archived_id, OWNER_A, "discover", "kn-IN", archived=True),
        }
    )
    service = IdeaService(repo, projects)

    idea = service.create_idea(
        OWNER_A, project_id=discover_id, title="First bake", story="Baked 12 cakes.", language="en"
    )
    assert service.get_idea(OWNER_A, idea.id).version == 1

    # Foreign owner cannot read, update, delete or hand off.
    with pytest.raises(IdeaServiceError, match="not found"):
        service.get_idea(OWNER_B, idea.id)
    with pytest.raises(IdeaServiceError, match="not found"):
        service.prepare_express_handoff(OWNER_A, idea_id=idea.id, target_project_id=foreign_id)
    with pytest.raises(IdeaServiceError, match="Express"):
        service.prepare_express_handoff(OWNER_A, idea_id=idea.id, target_project_id=discover_id)

    # Optimistic concurrency protects edits.
    updated = service.update_idea(OWNER_A, idea.id, expected_version=1, title="My first bake")
    assert updated.version == 2
    with pytest.raises(IdeaServiceError, match="updated elsewhere"):
        service.update_idea(OWNER_A, idea.id, expected_version=1, title="Stale edit")

    # Archived source blocks new saves.
    with pytest.raises(IdeaServiceError, match="archived"):
        service.create_idea(OWNER_A, project_id=archived_id, title="X", story="Y", language="en")

    # Valid Express handoff copies reviewed text only.
    handoff = service.prepare_express_handoff(
        OWNER_A, idea_id=idea.id, target_project_id=express_id
    )
    assert handoff.title == "My first bake"
    assert handoff.story == "Baked 12 cakes."

    service.delete_idea(OWNER_A, idea.id)
    with pytest.raises(IdeaServiceError, match="not found"):
        service.get_idea(OWNER_A, idea.id)


# ---------------------------------------------------------------------------
# DiscoverWorkflow tests
# ---------------------------------------------------------------------------


def test_discover_workflow_voice_turn_anti_repeat_grounding_and_optional_tts():
    class _FakeSTT:
        def transcribe(self, speech, mime, language=None):
            return {"transcript": "I taught my grandmother how to use UPI.", "language": "hi-IN"}

    llm_replies = iter(
        [
            {
                "assistant_text": "What sparked that moment?",
                "idea_suggestions": [],
            },
            {
                "assistant_text": "How did she react after her first payment?",
                "idea_suggestions": [
                    {
                        "title": "Teaching UPI",
                        "story": "How I helped my grandmother try digital payments.",
                        "source_quotes": ["taught my grandmother how to use UPI"],
                    },
                    {
                        "title": "Invented prize",
                        "story": "We won a national award.",
                        "source_quotes": ["won a national award"],
                    },
                ],
            },
        ]
    )

    class _FakeLLM:
        def compose(self, task, context):
            assert task == "discover"
            return next(llm_replies)

    narrator = _FakeNarrator()
    workflow = DiscoverWorkflow(_FakeSTT(), _FakeLLM(), narrator)
    result = workflow.run_turn(
        DiscoverTurnInput(
            language="en-IN",
            speech=io.BytesIO(b"fixture-audio"),
            speech_mime="audio/wav",
            history=(InterviewMessage("assistant", "What sparked that moment?", "en-IN"),),
            speak_reply=True,
            voice="shubh",
        )
    )
    assert result.assistant_question == "How did she react after her first payment?"
    assert "language_mismatch" in result.warnings
    assert len(result.idea_suggestions) == 2
    assert result.idea_suggestions[0].grounded is True
    assert result.idea_suggestions[1].grounded is False
    assert any(flag["kind"] == "unsupported_claim" for flag in result.flags)
    assert result.narration is not None and narrator.calls


def test_discover_workflow_rejects_empty_speech_and_survives_tts_failure():
    class _EmptySTT:
        def transcribe(self, speech, mime, language=None):
            return {"transcript": "   ", "language": "en-IN"}

    class _SimpleLLM:
        def compose(self, task, context):
            return {"assistant_text": "Tell me more about your day.", "idea_suggestions": []}

    with pytest.raises(DiscoverWorkflowError, match="No speech"):
        DiscoverWorkflow(_EmptySTT(), _SimpleLLM()).run_turn(
            DiscoverTurnInput(
                language="en-IN", speech=io.BytesIO(b"silence"), speech_mime="audio/wav"
            )
        )

    res = DiscoverWorkflow(_EmptySTT(), _SimpleLLM(), _FakeNarrator(fail=True)).run_turn(
        DiscoverTurnInput(
            language="en-IN",
            text="I started gardening last month.",
            speak_reply=True,
            voice="shubh",
        )
    )
    assert res.narration is None
    assert "narration_unavailable" in res.warnings
