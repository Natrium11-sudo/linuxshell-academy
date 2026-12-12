"""Practice environment screen: task, simulated shell, hints and checking."""

from __future__ import annotations

import posixpath

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Header, Input, RichLog, Static

from ...checker.engine import check_task, localized_hints
from ...content.models import Lesson
from ...sandbox.session import SandboxSession
from ..format import task_markdown
from ..messages import LocaleChanged
from .base import AppScreen
from .safety import SafetyScreen


class ShellInput(Input):
    """Input line with Tab completion and Up/Down history."""

    BINDINGS = [
        Binding("tab", "complete", "", show=False),
        Binding("up", "history_previous", "", show=False),
        Binding("down", "history_next", "", show=False),
    ]

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._history_index: int | None = None

    @property
    def shell(self) -> SandboxSession | None:
        return getattr(self.screen, "session", None)

    def action_complete(self) -> None:
        session = self.shell
        if session is None:
            return
        if not self.value:
            # Nothing to complete on an empty line: Tab moves on to the
            # buttons instead of trapping the keyboard inside the input.
            self.screen.focus_next()
            return
        candidates = session.complete(self.value)
        if not candidates:
            return
        if len(candidates) == 1:
            head, _, _fragment = self.value.rpartition(" ")
            prefix = head + " " if head else ""
            self.value = prefix + candidates[0]
        else:
            common = posixpath.commonprefix(candidates)
            if len(common) > len(self.value):
                head, _, _fragment = self.value.rpartition(" ")
                prefix = head + " " if head else ""
                self.value = prefix + common
            screen = self.screen
            if hasattr(screen, "write_candidates"):
                screen.write_candidates(candidates)  # type: ignore[attr-defined]
        self.cursor_position = len(self.value)

    def action_history_previous(self) -> None:
        session = self.shell
        if session is None or not session.history:
            return
        lines = [record.line for record in session.history]
        if self._history_index is None:
            self._history_index = len(lines)
        self._history_index = max(0, self._history_index - 1)
        self.value = lines[self._history_index]
        self.cursor_position = len(self.value)

    def action_history_next(self) -> None:
        session = self.shell
        if session is None or not session.history:
            return
        lines = [record.line for record in session.history]
        if self._history_index is None:
            return
        if self._history_index >= len(lines) - 1:
            self._history_index = None
            self.value = ""
        else:
            self._history_index += 1
            self.value = lines[self._history_index]
        self.cursor_position = len(self.value)

    def reset_history(self) -> None:
        self._history_index = None


class PracticeScreen(AppScreen):
    """Solve one task at a time in a simulated shell."""

    BINDINGS = [
        Binding("f1", "show_hint", "", show=False),
        Binding("f5", "check", "", show=False),
        Binding("f6", "next_task", "", show=False),
        Binding("f7", "reset_task", "", show=False),
        Binding("f8", "reset_environment", "", show=False),
        Binding("f9", "show_solution", "", show=False),
    ]

    CONTENT_SCROLL = "#task-scroll"

    def __init__(self, lesson: Lesson, task_index: int = 0) -> None:
        super().__init__()
        self.lesson = lesson
        self.task_index = max(0, min(task_index, len(lesson.tasks) - 1))
        self.session: SandboxSession | None = None
        self.log_lines: list[Text] = []
        self.hint_text = ""
        self.solution_text = ""
        self.last_feedback = ""

    # ------------------------------------------------------------------ layout
    @property
    def task(self):
        return self.lesson.tasks[self.task_index]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(id="practice-top")
        with VerticalScroll(id="task-scroll"):
            yield Static(id="task-text")
        yield RichLog(id="terminal", wrap=True, highlight=False)
        yield ShellInput(placeholder=self.tr("practice.input_placeholder"), id="command")
        yield Static(id="status-line")
        with Horizontal(id="practice-buttons"):
            yield Button(self.tr("app.button.check"), id="btn-check", variant="primary")
            yield Button(self.tr("app.button.hint"), id="btn-hint")
            yield Button(self.tr("app.button.solution"), id="btn-solution")
            yield Button(self.tr("app.button.reset"), id="btn-reset")
            yield Button(self.tr("app.button.next_task"), id="btn-next", variant="success")
            yield Button(self.tr("app.button.back"), id="btn-back")
        yield self.hints("keys.practice")

    def on_mount(self) -> None:
        super().on_mount()
        # A saved session continues where the learner stopped.
        self.session = self.arch.session_for(self.lesson)
        self.save_task_start()
        self.replay_log()
        self.render_static()
        self.query_one("#command", ShellInput).focus()

    def on_unmount(self) -> None:
        if self.session is not None:
            self.arch.sandboxes.save(self.lesson.id, self.session)

    def on_locale_changed(self, message: LocaleChanged) -> None:
        # No recompose: it would drop the terminal output.
        self.query_one("#command", ShellInput).placeholder = self.tr("practice.input_placeholder")
        self.query_one("#btn-check", Button).label = self.tr("app.button.check")
        self.query_one("#btn-hint", Button).label = self.tr("app.button.hint")
        self.query_one("#btn-solution", Button).label = self.tr("app.button.solution")
        self.query_one("#btn-reset", Button).label = self.tr("app.button.reset")
        self.query_one("#btn-next", Button).label = self.tr("app.button.next_task")
        self.query_one("#btn-back", Button).label = self.tr("app.button.back")
        self.render_static()

    # ------------------------------------------------------------------ render
    def render_static(self) -> None:
        locale = self.arch.locale
        solved = self.arch.progress.task_state(self.lesson.id, self.task.id).solved
        states = self.arch.progress.task_states(self.lesson.id)
        icons = self.arch.icon
        dots = " ".join(
            icons("solved")
            if states.get(task.id) and states[task.id].solved
            else (icons("current") if index == self.task_index else icons("open"))
            for index, task in enumerate(self.lesson.tasks)
        )
        self.query_one("#practice-top", Static).update(
            f"[b]{self.lesson.title.get(locale)}[/b] · {self.tr('practice.title')} "
            f"[i]({self.tr('practice.simulated')})[/i] · "
            f"{self.tr('practice.task_label', index=self.task_index + 1, total=len(self.lesson.tasks))}  "
            f"[dim]{dots}[/dim]"
        )
        self.query_one("#task-text", Static).update(
            task_markdown(
                self.lesson,
                self.task,
                self.task_index + 1,
                locale,
                self.tr,
                hint=self.hint_text,
                solution=self.solution_text,
            )
        )
        status_parts = []
        if solved:
            status_parts.append(f"[green]{self.arch.icon('solved')} {self.tr('practice.solved')}[/green]")
        else:
            status_parts.append(f"[dim]{self.arch.icon('open')} {self.tr('practice.open')}[/dim]")
        if self.last_feedback:
            status_parts.append(self.last_feedback)
        else:
            status_parts.append(f"[dim]{self.tr('practice.check_hint')}[/dim]")
        self.query_one("#status-line", Static).update("  ".join(status_parts))
        self.query_one("#btn-next", Button).display = solved

    def replay_log(self) -> None:
        terminal = self.query_one("#terminal", RichLog)
        terminal.clear()
        for line in self.log_lines:
            terminal.write(line)

    def write_line(self, text: Text) -> None:
        self.log_lines.append(text)
        self.query_one("#terminal", RichLog).write(text)

    def write_candidates(self, candidates: list[str]) -> None:
        self.write_line(Text("  ".join(candidates), style="dim"))

    # ------------------------------------------------------------------ actions
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if self.session is None:
            return
        line = event.value.strip()
        source = self.query_one("#command", ShellInput)
        source.reset_history()
        source.value = ""
        if not line:
            return
        self.solution_text = ""
        self.write_line(Text(f"{self.session.prompt}{line}", style="bold"))
        result = self.session.run(line)
        if result.clear_screen:
            self.log_lines.clear()
            self.query_one("#terminal", RichLog).clear()
        if result.stdout:
            self.write_line(Text(result.stdout.rstrip("\n")))
        if result.stderr:
            self.write_line(Text(result.stderr.rstrip("\n"), style="red"))
        for warning in result.warnings:
            if warning is result.blocked:
                continue
            title = warning.title.get(self.arch.locale) if warning.title else warning.id
            self.notify(f"{self.tr('practice.warning_title')}: {title}", severity="warning", timeout=6)
        if result.blocked is not None:
            self.arch.push_screen(SafetyScreen(result.blocked))
        self.arch.sandboxes.save(self.lesson.id, self.session)
        service = getattr(self.session, "ai", None)
        if service is not None and service.take_created():
            # The AI wrote a lesson into the user's lesson directory.
            self.notify(self.tr("practice.lesson_created"), timeout=8)
        self.evaluate(announce=False)

    def evaluate(self, *, announce: bool) -> bool:
        if self.session is None:
            return False
        locale = self.arch.locale
        outcome = check_task(
            self.task,
            self.session,
            fail_hints=localized_hints(self.task, locale),
        )
        if outcome.ok:
            if not self.arch.progress.task_state(self.lesson.id, self.task.id).solved:
                self.arch.mark_task(self.lesson, self.task, True)
                self.write_line(Text(self.tr("feedback.task.solved"), style="bold green"))
            self.last_feedback = f"[green]{self.tr('practice.solved')}[/green]"
            self.hint_text = ""
            self.render_static()
            if self.arch.progress.lesson_status(self.lesson.id) == "completed":
                self.notify(self.tr("practice.lesson_complete"), severity="information")
            return True
        first = outcome.failed[0] if outcome.failed else None
        if first is not None:
            message = first.describe(self.arch.t)
            self.last_feedback = f"[yellow]{message}[/yellow]"
            if announce:
                self.write_line(Text(f"— {message}", style="yellow"))
                self.write_line(Text(self.tr("practice.check_hint"), style="dim"))
        self.render_static()
        return False

    def action_check(self) -> None:
        if not self.evaluate(announce=True):
            self.notify(self.tr("feedback.task.not_solved"), severity="warning")

    def action_show_hint(self) -> None:
        task = self.task
        if task.hint is None:
            self.notify(self.tr("practice.no_hint"))
            return
        self.hint_text = task.hint.get(self.arch.locale)
        self.arch.progress.record_hint(self.lesson.id, task.id)
        self.render_static()

    def action_show_solution(self) -> None:
        self.solution_text = "\n".join(self.task.solution.commands)
        self.write_line(Text(f"— {self.tr('practice.solution')}: " + ", ".join(self.task.solution.commands), style="cyan"))
        self.notify(self.tr("feedback.task.solution_revealed"))
        self.render_static()

    def action_reset_environment(self) -> None:
        self.arch.sandboxes.delete(self.lesson.id)
        self.arch.sandboxes.delete(self.task_key())
        self.session = self.arch.session_for(self.lesson, fresh=True)
        self.save_task_start()
        self.log_lines.clear()
        self.query_one("#terminal", RichLog).clear()
        self.hint_text = ""
        self.solution_text = ""
        self.last_feedback = ""
        self.arch.sandboxes.save(self.lesson.id, self.session)
        self.write_line(Text(self.tr("practice.reset_done"), style="dim"))
        self.render_static()
        self.query_one("#command", ShellInput).focus()

    def task_key(self) -> str:
        """Snapshot key of the environment this task started in."""
        return self.arch.sandboxes.task_key(self.lesson.id, self.task.id)

    def save_task_start(self) -> None:
        """Remember the state the current task was opened with (first visit only)."""
        if self.session is None:
            return
        key = self.task_key()
        if self.arch.sandboxes.load(key) is None:
            self.arch.sandboxes.save(key, self.session)

    def action_reset_task(self) -> None:
        """Undo everything done during the current task, keeping the lesson state."""
        snapshot = self.arch.sandboxes.load(self.task_key())
        session = self.arch.session_from_snapshot(self.lesson, snapshot) if snapshot else None
        if session is None:
            session = self.arch.session_for(self.lesson, fresh=True)
        self.session = session
        self.arch.sandboxes.save(self.lesson.id, self.session)
        self.hint_text = ""
        self.solution_text = ""
        self.last_feedback = ""
        self.write_line(Text(self.tr("practice.task_reset_done"), style="dim"))
        self.render_static()
        self.query_one("#command", ShellInput).focus()

    def action_next_task(self) -> None:
        if self.task_index + 1 < len(self.lesson.tasks):
            self.task_index += 1
            self.hint_text = ""
            self.solution_text = ""
            self.last_feedback = ""
            self.save_task_start()
            self.render_static()
            self.query_one("#command", ShellInput).focus()
        else:
            self.notify(self.tr("practice.lesson_complete"))
            self.action_back()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        handlers = {
            "btn-check": self.action_check,
            "btn-hint": self.action_show_hint,
            "btn-solution": self.action_show_solution,
            "btn-reset": self.action_reset_environment,
            "btn-next": self.action_next_task,
            "btn-back": self.action_back,
        }
        handler = handlers.get(event.button.id or "")
        if handler is not None:
            handler()
