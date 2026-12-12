"""Turn content models into Markdown for the Textual screens."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from ..config import LOCALE_LABELS
from ..content.models import CommandEntry, Lesson, Task
from ..storage.progress import TaskState

Translate = Callable[..., str]


def _level(lesson: Lesson, t: Translate) -> str:
    return t(f"app.level.{lesson.level}")


def lesson_markdown(
    lesson: Lesson,
    locale: str,
    t: Translate,
    task_states: Mapping[str, TaskState] | None = None,
    icon: Callable[[str], str] | None = None,
) -> str:
    """Full lesson text for the reading pane."""
    states = task_states or {}
    icon = icon or (lambda name: "•")
    lines: list[str] = [
        f"# {lesson.title.get(locale)}",
        "",
        f"*{lesson.summary.get(locale)}*",
        "",
        f"`{t('lesson.minutes', minutes=lesson.estimated_minutes)}` · {_level(lesson, t)}",
        "",
    ]
    if lesson.prerequisites:
        lines.append(f"`{', '.join(lesson.prerequisites)}`")
        lines.append("")

    lines += [f"## {t('lesson.goals')}", ""]
    lines += [f"- {goal}" for goal in lesson.goals.get(locale)]
    lines.append("")

    lines += [f"## {t('lesson.theory')}", ""]
    for section in lesson.theory:
        heading = section.heading.get(locale) if section.heading else ""
        if heading:
            lines += [f"### {heading}", ""]
        lines += [section.body.get(locale).strip(), ""]

    if lesson.examples:
        lines += [f"## {t('lesson.examples')}", ""]
        for example in lesson.examples:
            lines.append(f"**`{example.command}`**")
            lines.append("")
            lines.append(example.explanation.get(locale))
            if example.output:
                lines += ["", "```text", example.output, "```"]
            lines.append("")

    if lesson.tasks:
        lines += [f"## {t('lesson.tasks')}", ""]
        for index, task in enumerate(lesson.tasks, start=1):
            state = states.get(task.id)
            mark = icon("solved") if state and state.solved else icon("open")
            lines.append(f"- {mark} {index}. {task.text.get(locale)}")
        lines.append("")
        if states:
            solved = sum(1 for task in lesson.tasks if states.get(task.id) and states[task.id].solved)
            lines += [f"*{solved}/{len(lesson.tasks)}*", ""]

    if lesson.common_mistakes:
        lines += [f"## {t('lesson.mistakes')}", ""]
        lines += [f"- {item}" for item in lesson.common_mistakes.get(locale)]
        lines.append("")

    if lesson.related_commands:
        lines += [f"## {t('lesson.related')}", ""]
        lines.append(" · ".join(f"`{name}`" for name in lesson.related_commands))
        lines.append("")

    if lesson.archwiki:
        lines += [f"## {t('lesson.links')}", ""]
        # Plain text instead of a Markdown link: a link could only be followed
        # with the mouse, and this app is meant to be used with the keyboard.
        lines += [f"- {link.title.get(locale)} — {link.url}" for link in lesson.archwiki]
        lines.append("")

    if lesson.simulation_note:
        lines += [f"## {t('lesson.simulation')}", "", lesson.simulation_note.get(locale).strip(), ""]
    return "\n".join(lines)


def task_markdown(lesson: Lesson, task: Task, index: int, locale: str, t: Translate, hint: str = "", solution: str = "") -> str:
    """Compact task panel shown above the practice terminal."""
    total = len(lesson.tasks)
    lines = [f"**{t('practice.task_label', index=index, total=total)}**", "", task.text.get(locale)]
    if hint:
        lines += ["", f"> **{t('practice.hint')}:** {hint}"]
    if solution:
        lines += ["", f"> **{t('practice.solution')}:** " + " · ".join(f"`{line}`" for line in solution.splitlines())]
    return "\n".join(lines)


def command_markdown(entry: CommandEntry, locale: str, t: Translate) -> str:
    """Detail pane of the command reference."""
    lines: list[str] = [f"# {entry.name}", "", f"*{entry.short.get(locale)}*", ""]
    lines += [f"**{t('reference.syntax')}:** `{entry.syntax}`", ""]
    lines += [entry.description.get(locale).strip(), ""]
    if entry.options:
        lines += [f"## {t('reference.options')}", ""]
        for flag_text, description in entry.options:
            lines.append(f"- `{flag_text}` — {description.get(locale)}")
        lines.append("")
    if entry.examples:
        lines += [f"## {t('reference.examples')}", ""]
        for example in entry.examples:
            lines += [f"**`{example.command}`**", "", example.explanation.get(locale), ""]
    if entry.mistakes:
        lines += [f"## {t('reference.mistakes')}", ""]
        lines += [f"- {item}" for item in entry.mistakes.get(locale)]
        lines.append("")
    if entry.risk:
        lines += [f"## {t('reference.risk')}", "", entry.risk.get(locale).strip(), ""]
    if entry.when:
        lines += [f"## {t('reference.when')}", "", entry.when.get(locale).strip(), ""]
    if entry.related:
        lines += [f"## {t('reference.related')}", ""]
        lines.append(" · ".join(f"`{name}`" for name in entry.related))
        lines.append("")
    lines += [
        "---",
        f"`{t('reference.manual_hint', name=entry.name)}`",
    ]
    if entry.archwiki:
        lines += ["", entry.archwiki]
    return "\n".join(lines)


def progress_bar(done: int, total: int, full: str = "█", empty: str = "░", width: int = 14) -> str:
    """A compact text progress bar that works in every theme and glyph mode."""
    if width <= 0:
        return ""
    if total <= 0:
        return empty * width
    clamped = max(0, min(done, total))
    filled = round(clamped / total * width)
    return full * filled + empty * (width - filled)


def percentage(done: int, total: int) -> int:
    """Integer percentage without division-by-zero surprises."""
    return round(done / total * 100) if total else 0


def locale_label(locale: str) -> str:
    return LOCALE_LABELS.get(locale, locale)
