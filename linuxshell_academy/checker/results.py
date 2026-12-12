"""Results of a task check, including the reason for a failure."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CheckOutcome:
    """Outcome of one check condition."""

    check: str
    ok: bool
    reason: str
    params: Mapping[str, object] = field(default_factory=dict)
    fail_hint: str | None = None

    def describe(self, translate) -> str:
        """Human readable failure text in the active language."""
        if self.ok:
            return translate(f"feedback.check.ok.{self.check}")
        if self.fail_hint:
            return self.fail_hint
        return translate(f"feedback.check.{self.check}.{self.reason}", **dict(self.params))


@dataclass(frozen=True)
class TaskOutcome:
    """Aggregate outcome: all checks of a task."""

    task_id: str
    outcomes: tuple[CheckOutcome, ...]

    @property
    def ok(self) -> bool:
        return all(outcome.ok for outcome in self.outcomes)

    @property
    def failed(self) -> tuple[CheckOutcome, ...]:
        return tuple(outcome for outcome in self.outcomes if not outcome.ok)
