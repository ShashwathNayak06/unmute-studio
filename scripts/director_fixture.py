"""DEV FIXTURE only. This module is outside the API image and production imports."""

import os
import sys
import time
from typing import BinaryIO

from app.core.config import settings
from app.providers.sarvam.client import LanguageModel, Narration, SpeechToText, Translation
from app.schemas.director import MediaRequest, WorkflowRequest
from app.services import director

LABEL = "DEV FIXTURE"


class FakeSpeech:
    def transcribe(self, speech: BinaryIO, mime: str, language: str | None = None) -> dict:
        return {"assistant_text": f"{LABEL} · sample transcript"}


class FakeModel:
    def compose(self, task: str, context: dict) -> dict:
        if task == "plan":
            steps = []
            if context["assets"]:
                steps.append({"op": "transcribe", "asset_id": context["assets"][0]["asset_id"]})
            return {"proposed_steps": [*steps, {"op": "draft", "format": "post"}]}
        return {
            "draft": {
                "format": "post",
                "asset_ids": [],
                "language": context["language"],
                "body": {"text": f"{LABEL} · sample post\n\n" + context["messages"][-1]},
            }
        }


class FakeTranslation:
    def localise(self, segments: list[str], source: str, target: str) -> list[str]:
        return [f"{LABEL} · {target}" for _ in segments]


class FakeNarration:
    def narrate(self, text: str, language: str, voice: str) -> dict:
        return {"assistant_text": f"{LABEL} · no audio generated"}


def render(request: MediaRequest) -> dict:
    return {"warnings": [f"{LABEL} · no media generated"], "outputs": []}


def fixtures() -> director.Registry:
    from io import BytesIO

    model: LanguageModel = FakeModel()
    speech: SpeechToText = FakeSpeech()
    translator: Translation = FakeTranslation()
    narrator: Narration = FakeNarration()

    def draft(request: WorkflowRequest) -> dict:
        time.sleep(1)  # Give local reviewers time to exercise cancellation.
        return model.compose("express", request.model_dump(mode="json"))

    return director.Registry(
        planner=lambda req: model.compose("plan", req.model_dump(mode="json")),
        tools={
            "draft": draft,
            "transcribe": lambda req: speech.transcribe(
                BytesIO(), req.assets[0].mime, req.language
            ),
            "translate": lambda req: {
                "assistant_text": translator.localise(
                    ["sample"], req.language, req.target_language or "en"
                )[0]
            },
            "narrate": lambda req: narrator.narrate("sample", req.language, "fixture"),
        },
        renderer=render,
        languages=frozenset({"en", "en-IN", "kn", "kn-IN", "hi", "hi-IN"}),
        fixture=True,
    )


def install() -> None:
    if (
        any(
            os.getenv(k, "development") not in {"development", "test"}
            for k in ("APP_ENV", "ENVIRONMENT", "NODE_ENV")
        )
        or settings.web_origin.host not in {"localhost", "127.0.0.1"}
        or [(h["host"], h["port"]) for h in settings.database_url.hosts()] != [("127.0.0.1", 15432)]
        or settings.database_url.path != "/unmute"
        or settings.redis_url.host != "127.0.0.1"
        or settings.redis_url.port != 16379
        or settings.s3_endpoint_url.host != "127.0.0.1"
    ):
        raise RuntimeError("DEV FIXTURE requires local development services")
    director.registry = fixtures()


if __name__ == "__main__":
    install()
    if sys.argv[1:] == ["api"]:
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=8000, access_log=False)
    elif sys.argv[1:] == ["worker"]:
        from app.tasks.worker import celery_app

        celery_app.worker_main(
            [
                "worker",
                "-Q",
                "director_fixture",
                "--concurrency=1",
                "-l",
                "WARNING",
                "--hostname=fixture@%h",
            ]
        )
    else:
        raise SystemExit("Choose api or worker")
