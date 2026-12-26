"""Core dispatch ports. No feature task is installed by importing this module."""

from dataclasses import dataclass
from typing import Literal, Protocol

from app.models.platform import Job
from app.schemas.platform import Wire

Operation = Literal["interview", "localise", "narrate"]
ROUTES: dict[Operation, tuple[str, str]] = {
    "interview": ("discover.interview", "interactive"),
    "localise": ("discover.localise", "interactive"),
    "narrate": ("discover.narrate", "media"),
}


class RegisteredTask(Protocol):
    name: str

    def apply_async(self, *, args: list[str], queue: str) -> object: ...


@dataclass(frozen=True)
class Binding:
    task: RegisteredTask
    request: type[Wire]


class TaskRegistry:
    def __init__(self):
        self._bindings: dict[Operation, Binding] = {}

    def register(self, operation: Operation, *, task: RegisteredTask, request: type[Wire]) -> None:
        if (
            operation not in ROUTES
            or task.name != ROUTES[operation][0]
            or operation in self._bindings
        ):
            raise ValueError("Invalid or duplicate task binding")
        if not issubclass(request, Wire) or request is Wire:
            raise ValueError("A validated request is required")
        self._bindings[operation] = Binding(task, request)

    def resolve(self, operation: Operation) -> Binding | None:
        return self._bindings.get(operation)

    def enabled(self) -> tuple[Operation, ...]:
        # Feature handlers and spoken reply policy are still pending.
        return tuple(k for k in self._bindings if k == "interview")

    def publish(self, row: Job) -> None:
        if (
            row.operation not in self.enabled()
            or not row.id
            or not row.input
            or row.input.get("speak_reply")
        ):
            raise RuntimeError("Feature task unavailable")
        binding = self._bindings[row.operation]
        binding.task.apply_async(args=[str(row.id)], queue=ROUTES[row.operation][1])


feature_tasks = TaskRegistry()
