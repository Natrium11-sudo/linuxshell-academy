"""Multiple-choice quiz for a lesson."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Header, Label, ListItem, ListView, Markdown

from ...content.models import Lesson
from .base import AppScreen


class QuizScreen(AppScreen):
    """One question at a time, answered with number keys or the list."""

    BINDINGS = [
        Binding("n", "next_question", "Next", show=False),
        *[Binding(str(number), f"choose({number - 1})", show=False) for number in range(1, 10)],
    ]

    CONTENT_SCROLL = "#quiz-body"

    def __init__(self, lesson: Lesson) -> None:
        super().__init__()
        self.lesson = lesson
        self.index = 0
        self.selected: int | None = None
        self.answered = False

    @property
    def question(self):
        return self.lesson.quiz[self.index]

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll(id="quiz-body"):
            yield Markdown(self.question_markdown())
            yield Markdown("", id="quiz-feedback")
        yield ListView(
            *[
                ListItem(Label(option.text.get(self.arch.locale), markup=False), id=f"opt-{index}")
                for index, option in enumerate(self.question.options)
            ],
            id="quiz-options",
        )
        with Horizontal(id="quiz-actions"):
            yield Button(self.tr("quiz.check"), id="btn-check", variant="primary")
            yield Button(self.tr("quiz.next"), id="btn-next")
            yield Button(self.tr("app.button.back"), id="btn-back")
        yield self.hints("keys.quiz")

    def on_mount(self) -> None:
        super().on_mount()
        self.prepare_question()

    def prepare_question(self) -> None:
        """Reset the controls of a freshly composed question."""
        self.query_one("#btn-next", Button).display = False
        options = self.query_one("#quiz-options", ListView)
        options.index = 0
        options.focus()

    def question_markdown(self) -> str:
        locale = self.arch.locale
        lines = [
            f"# {self.tr('quiz.title')}",
            "",
            f"*{self.tr('quiz.question', index=self.index + 1, total=len(self.lesson.quiz))}*",
            "",
            f"### {self.question.question.get(locale)}",
        ]
        return "\n".join(lines)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        identifier = event.item.id if event.item else ""
        if identifier and identifier.startswith("opt-"):
            self.choose(int(identifier.split("-")[1]))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-check":
            self.check()
        elif event.button.id == "btn-next":
            self.advance()
        elif event.button.id == "btn-back":
            self.action_back()

    def action_choose(self, index: int) -> None:
        self.choose(index)

    def choose(self, index: int) -> None:
        if self.answered or not 0 <= index < len(self.question.options):
            return
        self.selected = index
        self.check()

    def check(self) -> None:
        if self.selected is None:
            self.notify(self.tr("quiz.choose"))
            return
        option = self.question.options[self.selected]
        self.arch.progress.record_quiz(self.lesson.id, self.question.id, option.correct)
        self.answered = True
        self.query_one("#quiz-options", ListView).disabled = True
        if option.correct:
            verdict = f"**{self.tr('quiz.correct')}**"
        else:
            correct_index = next(
                (index for index, candidate in enumerate(self.question.options) if candidate.correct), 0
            )
            correct_text = self.question.options[correct_index].text.get(self.arch.locale)
            verdict = f"**{self.tr('quiz.incorrect')}** — {correct_text}"
        lines = [verdict]
        if self.question.explanation:
            lines += [
                "",
                self.tr("quiz.explanation") + ":",
                "",
                self.question.explanation.get(self.arch.locale),
            ]
        self.query_one("#quiz-feedback", Markdown).update("\n".join(lines))
        next_button = self.query_one("#btn-next", Button)
        next_button.display = True
        next_button.focus()

    def action_next_question(self) -> None:
        self.advance()

    def advance(self) -> None:
        if not self.answered:
            self.check()
            return
        if self.index + 1 >= len(self.lesson.quiz):
            self.notify(self.tr("quiz.done"))
            self.action_back()
            return
        self.index += 1
        self.selected = None
        self.answered = False
        self.refresh(recompose=True)
        self.call_after_refresh(self.prepare_question)
