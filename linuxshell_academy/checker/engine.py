"""Run all checks of a task and collect localized feedback."""

from __future__ import annotations

from ..content.models import Task
from .checks import CHECK_TYPES, CheckContext
from .results import CheckOutcome, TaskOutcome


def check_task(
    task: Task,
    session,
    *,
    fail_hints: dict[str, str] | None = None,
) -> TaskOutcome:
    """Evaluate every check of ``task``; all conditions must hold.

    ``fail_hints`` maps check index to a localized hint (the language is chosen
    by the caller, so this module stays free of translation state).
    """
    outcomes: list[CheckOutcome] = []
    hints = fail_hints or {}
    for index, check in enumerate(task.checks):
        function = CHECK_TYPES.get(check.type)
        if function is None:
            outcomes.append(
                CheckOutcome(
                    check=check.type,
                    ok=False,
                    reason="unknown",
                    params={},
                    fail_hint=hints.get(str(index)),
                )
            )
            continue
        context = CheckContext(session, check.params)
        try:
            ok, reason, params = function(context)
        except Exception as exc:  # noqa: BLE001 - a broken check must not crash the app
            ok, reason, params = False, "error", {"error": type(exc).__name__}
        outcomes.append(
            CheckOutcome(
                check=check.type,
                ok=ok,
                reason=reason,
                params=params,
                fail_hint=hints.get(str(index)),
            )
        )
    return TaskOutcome(task_id=task.id, outcomes=tuple(outcomes))


def localized_hints(task: Task, locale: str) -> dict[str, str]:
    """Collect per-check ``fail_hint`` texts for one locale."""
    hints: dict[str, str] = {}
    for index, check in enumerate(task.checks):
        if check.fail_hint is not None:
            hints[str(index)] = check.fail_hint.get(locale)
    return hints
