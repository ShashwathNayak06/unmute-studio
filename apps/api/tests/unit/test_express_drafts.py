"""DEV FIXTURE. No network, production data or shared worker required."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.providers.sarvam.client import ProviderError
from app.schemas.express_drafts import DraftInput
from app.schemas.personality import Profile
from app.services.authenticity import check_authenticity
from app.services.personality import Personality, Snapshot
from app.tasks.express_drafts import DraftWork, generate_post

SOURCE = "मैंने ३ books पढ़ीं।"


@pytest.mark.parametrize(
    "source,post,category",
    [
        ("I met Mira.", "I met Priya.", "name"),
        ("I read 12 books.", "I read 2 books.", "number"),
        ("We met on 2025-08-04.", "We met on 2025-04-08.", "date"),
        ("I read a book.", "I won a prize.", "first-person claim"),
        ("I won nothing.", "I won.", "first-person claim"),
        ("मैं घर गया।", "मैंने किताब लिखी।", "first-person claim"),
        ("ನನ್ನ ಹೆಸರು ಆಶಾ", "ನನ್ನ ಹೆಸರು ಮೀರಾ", "name"),
        ("Five books", "Seven books", "number"),
    ],
)
def test_flags(source, post, category):
    flags = check_authenticity(source, post)
    assert any(category in flag.suggestion and flag.excerpt in post for flag in flags)
    assert all(flag.kind == "unsupported_claim" and flag.field == "body.text" for flag in flags)


def test_unchanged_mixed_text():
    assert check_authenticity(SOURCE, SOURCE.replace("३", "3")) == []
    assert len(check_authenticity("none", " ".join(str(i) for i in range(100)))) <= 40


@pytest.fixture
def setup():
    job, owner, project, parent = uuid4(), uuid4(), uuid4(), uuid4()
    request = DraftInput.model_validate(
        {
            "language": "hi-IN",
            "format": "post",
            "turn": {"language": "hi", "text": SOURCE, "base_revision_id": parent},
        }
    )
    work = DraftWork(owner, project, request, parent, "Earlier version with 50 books.")
    jobs, repo, llm = Mock(), Mock(), Mock()
    jobs.claim.return_value = work
    jobs.active.return_value = True
    repo.read.return_value = None
    llm.compose.return_value = {"text": SOURCE}

    def run():
        generate_post(job, jobs=jobs, personality=Personality(repo), llm=llm)

    return run, jobs, repo, llm, work


def snapshot(consent):
    return Snapshot(
        Profile(
            tone="Calm", vocabulary=[], storytelling="", languages=[], learning_consent=consent
        ),
        uuid4(),
    )


@pytest.mark.parametrize("consent", [True, False, None])
def test_current_profile_only(setup, consent):
    run, jobs, repo, llm, work = setup
    if consent is not None:
        repo.read.return_value = snapshot(consent)
    llm.compose.return_value = {"text": "मैंने 50 books पढ़ीं।"}
    run()
    repo.read.assert_called_with(work.owner_id)
    task, context = llm.compose.call_args.args
    assert task == "draft" and context["user_text"] == SOURCE and context["language"] == "hi-IN"
    assert context["history"][0]["text"] == work.previous_text
    if consent:
        assert context["approved_profile"] == {"learning_consent": True, "tone": "Calm"}
    else:
        assert "approved_profile" not in context
    _, submitted, post, flags, version = jobs.complete.call_args.args
    assert submitted == work and post.format == "post" and post.asset_ids == []
    assert any(f.excerpt == "50" for f in flags)
    assert (version is not None) == bool(consent)


@pytest.mark.parametrize(
    "case", ["stale", "cancelled", "late", "duplicate", "withdrawn", "deleted"]
)
def test_late_or_stale_work_never_publishes(setup, case):
    run, jobs, repo, llm, work = setup
    if case == "stale":
        work.request.turn.base_revision_id = uuid4()
    if case == "cancelled":
        jobs.active.return_value = False
    if case == "late":
        jobs.active.side_effect = [True, False]
    if case == "duplicate":
        jobs.claim.return_value = None
    if case in ["withdrawn", "deleted"]:
        repo.read.side_effect = [snapshot(True), None if case == "deleted" else snapshot(False)]
    if case in ["stale", "withdrawn", "deleted"]:
        with pytest.raises(
            ProviderError, match="stale_revision" if case == "stale" else "consent_conflict"
        ):
            run()
    else:
        run()
    jobs.complete.assert_not_called()
    if case in ["stale", "duplicate", "cancelled"]:
        llm.compose.assert_not_called()


@pytest.mark.parametrize(
    "reply,code",
    [
        ({"text": SOURCE, "publish": True}, "invalid_provider_response"),
        ({"text": " "}, "invalid_provider_response"),
        ({"text": "bad\x00"}, "invalid_provider_response"),
        ({"text": "I read three books."}, "language_mismatch"),
        ({"text": "मैंने तीन किताबें पढ़ीं।"}, "language_mismatch"),
    ],
)
def test_invalid_or_translated_output(setup, reply, code):
    run, jobs, _, llm, _ = setup
    llm.compose.return_value = reply
    with pytest.raises(ProviderError, match=code):
        run()
    jobs.complete.assert_not_called()
