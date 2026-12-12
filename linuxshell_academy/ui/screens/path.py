"""Learning path: modules as branches, lessons as leaves."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import Header, Input, Static, Tree

from ...content.models import Lesson
from ...storage.progress import COMPLETED
from ...ui.format import percentage, progress_bar
from .base import AppScreen
from .lesson import LessonScreen


class PathScreen(AppScreen):
    """Tree of modules and lessons, filtered by difficulty and a search text."""

    BINDINGS = [Binding("/", "focus_search", "", show=False)]

    def __init__(self) -> None:
        super().__init__()
        self.query_text = ""

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self.tr("path.title"), classes="title")
        yield Static(self.tr("path.subtitle"), classes="subtitle")
        yield Static(
            self.tr("path.system_note", system=self.tr(f"system.{self.arch.system}")),
            id="path-system",
            classes="note",
        )
        yield Static(self.stats_markup(), id="path-stats", classes="note")
        yield Input(placeholder=self.tr("path.search_placeholder"), id="path-search")
        tree: Tree[str] = Tree(self.tr("path.title"), id="path-tree")
        tree.show_root = False
        yield tree
        yield self.hints("keys.path")

    def stats_markup(self) -> str:
        summary = self.arch.progress.summary(self.arch.visible_task_index())
        icons = self.arch.icon
        completed = int(summary["lessons_completed"])
        total = int(summary["lessons_total"])
        bar = progress_bar(completed, total, icons("bar_full"), icons("bar_empty"))
        return (
            f"[cyan]{bar}[/cyan] "
            f"{self.tr('path.stats', completed=completed, total=total, percent=percentage(completed, total))}"
        )

    def on_mount(self) -> None:
        super().on_mount()
        self.fill_tree()
        self.query_one("#path-tree", Tree).focus()

    def on_screen_resume(self) -> None:
        """Pick up a changed distribution from the settings."""
        super().on_screen_resume()
        if not self.filter_changed():
            return
        self.refresh(recompose=True)
        self.call_after_refresh(self.focus_tree)

    def focus_tree(self) -> None:
        self.query_one("#path-tree", Tree).focus()

    # ---------------------------------------------------------------- filtering
    def _matches(self, lesson: Lesson, needle: str) -> bool:
        locale = self.arch.locale
        haystack = " ".join(
            [
                lesson.id,
                lesson.title.get("en"),
                lesson.title.get(locale),
                lesson.summary.get("en"),
                lesson.summary.get(locale),
                " ".join(lesson.tags),
            ]
        ).lower()
        return needle in haystack

    def fill_tree(self) -> None:
        tree = self.query_one("#path-tree", Tree)
        tree.clear()
        difficulty = self.arch.settings.difficulty
        locale = self.arch.locale
        icons = self.arch.icon
        needle = self.query_text.strip().lower()
        next_lesson = self.arch.next_lesson_for_user()
        shown = 0
        modules = sorted(self.arch.repository.modules.values(), key=lambda item: item.order)
        visible_lessons = self.arch.visible_lessons()
        for module in modules:
            lessons = [lesson for lesson in visible_lessons if lesson.module == module.id]
            if not lessons:
                branch = tree.root.add(f"{module.title.get(locale)}", expand=False)
                branch.add_leaf(f"· {self.tr('path.coming_soon')}")
                continue
            visible = [lesson for lesson in lessons if difficulty in ("all", lesson.level)]
            if needle:
                visible = [lesson for lesson in visible if self._matches(lesson, needle)]
            if not visible:
                continue
            completed = sum(
                1 for lesson in lessons if self.arch.progress.lesson_status(lesson.id) == COMPLETED
            )
            title = (
                f"{module.title.get(locale)}  "
                f"[dim]{completed}/{len(lessons)}[/dim]"
            )
            branch = tree.root.add(title, expand=True)
            for lesson in visible:
                status = self.arch.progress.lesson_status(lesson.id)
                if status == COMPLETED:
                    mark = icons("solved")
                elif next_lesson is not None and lesson.id == next_lesson.id:
                    mark = icons("current")
                else:
                    mark = icons("open")
                label = f"{mark} {lesson.title.get(locale)}"
                if self.arch.settings.glyphs == "unicode":
                    label += f"   [dim]{self.tr(f'app.level.{lesson.level}')}[/dim]"
                branch.add_leaf(label, data=lesson.id)
                shown += 1
        if not shown:
            tree.root.add_leaf(self.tr("path.empty"))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "path-search":
            self.query_text = event.value
            self.fill_tree()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "path-search":
            self.query_one("#path-tree", Tree).focus()

    def on_key(self, event) -> None:
        """Esc in the search field clears the filter instead of leaving the screen."""
        search = self.query_one("#path-search", Input)
        if event.key == "escape" and search.has_focus:
            event.stop()
            self.query_text = ""
            search.value = ""
            self.fill_tree()
            self.query_one("#path-tree", Tree).focus()

    def action_focus_search(self) -> None:
        self.query_one("#path-search", Input).focus()

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        lesson_id = event.node.data
        if isinstance(lesson_id, str):
            lesson = self.arch.repository.lesson(lesson_id)
            if lesson is not None:
                self.arch.push_screen(LessonScreen(lesson))
