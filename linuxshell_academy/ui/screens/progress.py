"""Progress overview and reset controls."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Header, Static

from ...storage.progress import COMPLETED
from ...ui.format import percentage, progress_bar
from .base import AppScreen
from .safety import ConfirmScreen


class ProgressScreen(AppScreen):
    """Shows completion per lesson and module, with a guarded reset."""

    CONTENT_SCROLL = "#progress-body"

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll(id="progress-body"):
            yield Static(self.progress_markup(), id="progress-content")
        with Horizontal(id="progress-actions"):
            yield Button(self.tr("progress.reset_all"), id="btn-reset-all", variant="error")
            yield Button(self.tr("app.button.back"), id="btn-back")
        yield self.hints("keys.screen")

    def progress_markup(self) -> str:
        locale = self.arch.locale
        progress = self.arch.progress
        icons = self.arch.icon
        summary = progress.summary(self.arch.visible_task_index())
        completed = int(summary["lessons_completed"])
        total = int(summary["lessons_total"])
        bar = progress_bar(completed, total, icons("bar_full"), icons("bar_empty"))
        lines = [
            f"[b]{self.tr('progress.overall')}[/b]",
            f"[cyan]{bar}[/cyan] {percentage(completed, total)}%  "
            f"{completed}/{total} {self.tr('progress.lessons')} · "
            f"{summary['tasks_solved']}/{summary['tasks_total']} {self.tr('progress.tasks')}",
            "",
            f"[b]{self.tr('progress.modules')}[/b]",
            "",
        ]
        for module, lessons in self.arch.visible_lessons_by_module():
            solved_lessons = sum(
                1 for lesson in lessons if progress.lesson_status(lesson.id) == COMPLETED
            )
            tasks_done = 0
            tasks_total = 0
            for lesson in lessons:
                states = progress.task_states(lesson.id)
                tasks_total += len(lesson.tasks)
                tasks_done += sum(1 for state in states.values() if state.solved)
            module_bar = progress_bar(
                solved_lessons,
                len(lessons),
                icons("bar_full"),
                icons("bar_empty"),
                width=10,
            )
            lines.append(
                f"[cyan]{module_bar}[/cyan]  [b]{module.title.get(locale)}[/b]  "
                f"[dim]{solved_lessons}/{len(lessons)} {self.tr('progress.lessons')} · "
                f"{tasks_done}/{tasks_total} {self.tr('progress.tasks')}[/dim]"
            )
        if summary["tasks_solved"] == 0:
            lines += ["", f"[i]{self.tr('progress.empty')}[/i]"]
        return "\n".join(lines)

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#btn-back", Button).focus()

    def on_screen_resume(self) -> None:
        super().on_screen_resume()
        if not self.filter_changed():
            return
        self.refresh(recompose=True)
        self.call_after_refresh(lambda: self.query_one("#btn-back", Button).focus())

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-reset-all":
            self.arch.push_screen(
                ConfirmScreen(self.tr("progress.confirm_reset_all")), self.confirm_reset
            )
        elif event.button.id == "btn-back":
            self.action_back()

    def confirm_reset(self, confirmed: bool | None) -> None:
        if not confirmed:
            return
        self.arch.progress.reset_all()
        self.arch.sandboxes.reset_all()
        self.notify(self.tr("progress.reset_done"))
        self.refresh(recompose=True)
