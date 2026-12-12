"""Lesson view: explanation, task status and entry points to practice/quiz."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Header, Label, ListItem, ListView, Markdown, Static

from ...content.models import Lesson
from ..format import lesson_markdown
from .base import AppScreen
from .practice import PracticeScreen
from .quiz import QuizScreen


class LessonScreen(AppScreen):
    """Read a lesson, then solve its tasks in the practice environment."""

    BINDINGS = [
        Binding("p", "practice", "Practice", show=False),
        Binding("q", "quiz", "Quiz", show=False),
    ]

    CONTENT_SCROLL = "#lesson-body"

    def __init__(self, lesson: Lesson) -> None:
        super().__init__()
        self.lesson = lesson

    def compose(self) -> ComposeResult:
        locale = self.arch.locale
        states = self.arch.progress.task_states(self.lesson.id)
        yield Header()
        yield Static(self.meta_markup(), id="lesson-meta", classes="note")
        with VerticalScroll(id="lesson-body"):
            yield Markdown(
                lesson_markdown(
                    self.lesson, locale, self.tr, task_states=states, icon=self.arch.icon
                )
            )
        if self.lesson.tasks:
            yield Static(self.tr("lesson.tasks"), classes="section")
            items = []
            for index, task in enumerate(self.lesson.tasks, start=1):
                state = states.get(task.id)
                mark = self.arch.icon("solved") if state and state.solved else self.arch.icon("open")
                items.append(ListItem(Label(f"{mark} {index}. {task.text.get(locale)}", markup=False), id=task.id))
            yield ListView(*items, id="lesson-tasks")
        with Horizontal(id="lesson-actions"):
            yield Button(self.tr("lesson.start_practice"), id="btn-practice", variant="primary")
            if self.lesson.quiz:
                yield Button(self.tr("lesson.quiz"), id="btn-quiz")
            yield Button(self.tr("app.button.back"), id="btn-back")
        yield self.hints("keys.lesson")

    def meta_markup(self) -> str:
        status = self.arch.progress.lesson_status(self.lesson.id)
        meta = self.tr(
            "lesson.meta",
            minutes=self.lesson.estimated_minutes,
            level=self.tr(f"app.level.{self.lesson.level}"),
        )
        if status == "completed":
            meta += f"  ·  [green]{self.tr('lesson.completed_badge')}[/green]"
        return meta

    def on_mount(self) -> None:
        super().on_mount()
        target = "#lesson-tasks" if self.lesson.tasks else "#btn-practice"
        try:
            self.query_one(target).focus()
        except Exception:  # pragma: no cover - defensive for empty lessons
            pass

    def action_practice(self) -> None:
        self.open_practice(0)

    def action_quiz(self) -> None:
        if self.lesson.quiz:
            self.arch.push_screen(QuizScreen(self.lesson))
        else:
            self.notify(self.tr("lesson.no_quiz"))

    def open_practice(self, index: int) -> None:
        if not self.lesson.tasks:
            self.notify(self.tr("lesson.no_tasks"))
            return
        index = max(0, min(index, len(self.lesson.tasks) - 1))
        self.arch.push_screen(PracticeScreen(self.lesson, index))

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        task_id = event.item.id if event.item else None
        if not task_id:
            return
        for index, task in enumerate(self.lesson.tasks):
            if task.id == task_id:
                self.open_practice(index)
                return

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-practice":
            first_open = 0
            states = self.arch.progress.task_states(self.lesson.id)
            for index, task in enumerate(self.lesson.tasks):
                state = states.get(task.id)
                if not state or not state.solved:
                    first_open = index
                    break
            self.open_practice(first_open)
        elif event.button.id == "btn-quiz":
            self.arch.push_screen(QuizScreen(self.lesson))
        elif event.button.id == "btn-back":
            self.action_back()

    def on_screen_resume(self) -> None:
        super().on_screen_resume()
        if not self._locale_dirty:
            self.refresh(recompose=True)
            self.call_after_refresh(self.ensure_focus)
