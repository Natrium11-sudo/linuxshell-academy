"""Start screen: dashboard, continue shortcut and main menu."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import Header, Label, ListItem, ListView, Static

from ...content.models import Lesson
from ...ui.format import percentage, progress_bar
from .base import AppScreen
from .help import HelpScreen
from .lesson import LessonScreen
from .path import PathScreen
from .progress import ProgressScreen
from .reference import ReferenceScreen
from .settings import SettingsScreen


class HomeScreen(AppScreen):
    """Entry point with progress summary, a continue shortcut and a menu."""

    BINDINGS = [
        Binding("1", "menu('lessons')", "Lessons", show=False),
        Binding("2", "menu('reference')", "Reference", show=False),
        Binding("3", "menu('progress')", "Progress", show=False),
        Binding("4", "menu('settings')", "Settings", show=False),
        Binding("5", "menu('help')", "Help", show=False),
        Binding("6", "menu('quit')", "Quit", show=False),
        Binding("c", "continue_lesson", "Continue", show=False),
    ]

    def compose(self) -> ComposeResult:
        locale = self.arch.locale
        next_lesson = self.arch.next_lesson_for_user()
        yield Header()
        with Vertical(id="home-hero"):
            yield Static(self.tr("home.welcome"), id="home-title")
            yield Static(self.tr("app.tagline"), id="home-subtitle")
            yield Static(self.hero_markup(next_lesson), id="home-note")
        yield Static(self.summary_markup(), id="home-summary", classes="panel")
        items = []
        if next_lesson is not None:
            items.append(
                ListItem(
                    Label(
                        f"{self.arch.icon('current')} "
                        f"{self.tr('home.continue', title=next_lesson.title.get(locale))}",
                        markup=False,
                    ),
                    id="continue",
                )
            )
        items += [
            ListItem(Label(f"1  {self.tr('app.menu.lessons')}"), id="lessons"),
            ListItem(Label(f"2  {self.tr('app.menu.reference')}"), id="reference"),
            ListItem(Label(f"3  {self.tr('app.menu.progress')}"), id="progress"),
            ListItem(Label(f"4  {self.tr('app.menu.settings')}"), id="settings"),
            ListItem(Label(f"5  {self.tr('app.menu.help')}"), id="help"),
            ListItem(Label(f"6  {self.tr('app.menu.quit')}"), id="quit"),
        ]
        yield ListView(*items, id="home-menu")
        yield self.hints("keys.home")

    def hero_markup(self, next_lesson: Lesson | None) -> str:
        """One line that tells the learner what to do next."""
        icons = self.arch.icon
        if next_lesson is None:
            return f"{icons('done')} {self.tr('home.all_done')}"
        locale = self.arch.locale
        return (
            f"{icons('current')} {self.tr('home.continue', title=next_lesson.title.get(locale))}"
            f"[dim] · {self.tr('app.level.' + next_lesson.level)}"
            f" · {self.tr('lesson.minutes', minutes=next_lesson.estimated_minutes)}[/dim]"
        )

    def summary_markup(self) -> str:
        summary = self.arch.progress.summary(self.arch.visible_task_index())
        icons = self.arch.icon
        bar = progress_bar(
            int(summary["lessons_completed"]),
            int(summary["lessons_total"]),
            icons("bar_full"),
            icons("bar_empty"),
        )
        percent = percentage(int(summary["lessons_completed"]), int(summary["lessons_total"]))
        return (
            f"{icons('done')} {self.tr('home.lessons_completed')}: "
            f"[b]{summary['lessons_completed']}[/b] / {summary['lessons_total']}  "
            f"[cyan]{bar}[/cyan] {percent}%\n"
            f"{icons('solved')} {self.tr('home.tasks_solved')}: "
            f"[b]{summary['tasks_solved']}[/b] / {summary['tasks_total']}"
        )

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#home-summary", Static).border_title = self.tr("home.summary")
        self.query_one("#home-menu", ListView).focus()

    def on_screen_resume(self) -> None:
        """Rebuild the dashboard after the distribution changed."""
        super().on_screen_resume()
        if not self.filter_changed():
            return
        self.refresh(recompose=True)
        self.call_after_refresh(self.focus_menu)

    def focus_menu(self) -> None:
        self.query_one("#home-menu", ListView).focus()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        identifier = event.item.id if event.item else None
        if identifier == "continue":
            self.action_continue_lesson()
        elif identifier:
            self.action_menu(identifier)

    def action_menu(self, identifier: str) -> None:
        screens = {
            "lessons": PathScreen,
            "reference": ReferenceScreen,
            "progress": ProgressScreen,
            "settings": SettingsScreen,
            "help": HelpScreen,
        }
        if identifier == "quit":
            self.arch.exit()
            return
        screen_type = screens.get(identifier)
        if screen_type is not None:
            self.arch.push_screen(screen_type())

    def action_continue_lesson(self) -> None:
        lesson: Lesson | None = self.arch.next_lesson_for_user()
        if lesson is None:
            self.notify(self.tr("home.all_done"))
            return
        self.arch.push_screen(LessonScreen(lesson))
