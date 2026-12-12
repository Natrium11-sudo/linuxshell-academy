"""The Textual application: wiring between content, storage and the UI."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, SystemCommand
from textual.binding import Binding
from textual.screen import Screen
from textual.theme import Theme
from textual.widgets import Button

from . import __version__, config
from .ai.service import AIService
from .config import TRANSPARENCIES, no_color_requested
from .content.models import Lesson, Module
from .content.repository import ContentRepository
from .i18n.translator import Translator
from .sandbox.fixtures import build_vfs, load_fixture, merge_environment, sim_state_from
from .sandbox.safety import SafetyScanner
from .sandbox.session import SandboxSession
from .sandbox.snapshots import SandboxStore
from .storage.db import Database
from .storage.progress import COMPLETED, ProgressStore
from .storage.settings import SettingsStore
from .ui.messages import LocaleChanged
from .ui.screens.help import HelpScreen
from .ui.screens.home import HomeScreen
from .ui.screens.language import LanguageScreen
from .ui.screens.path import PathScreen
from .ui.screens.progress import ProgressScreen
from .ui.screens.reference import ReferenceScreen
from .ui.screens.settings import SettingsScreen

ICONS = {
    "unicode": {
        "solved": "✓",
        "open": "○",
        "done": "●",
        "in_progress": "◐",
        "not_started": "○",
        "current": "▶",
        "bar_full": "█",
        "bar_empty": "░",
    },
    "ascii": {
        "solved": "[x]",
        "open": "[ ]",
        "done": "[*]",
        "in_progress": "[-]",
        "not_started": "[ ]",
        "current": "->",
        "bar_full": "#",
        "bar_empty": "-",
    },
}


MONOCHROME_THEME = Theme(
    name="monochrome",
    primary="#ffffff",
    secondary="#bfbfbf",
    accent="#ffffff",
    foreground="#ffffff",
    background="#000000",
    success="#ffffff",
    warning="#ffffff",
    error="#ffffff",
    surface="#000000",
    panel="#141414",
    dark=True,
)


class LinuxShellApp(App):
    """Offline learning app for the Arch Linux terminal."""

    CSS_PATH = "ui/theme.tcss"
    TITLE = "LinuxShell Academy"
    SUB_TITLE = "Learn by doing"
    BINDINGS = [
        Binding("f1", "show_help", "Help", show=False),
        Binding("f2", "show_path", "Lessons", show=False),
        Binding("f3", "show_reference", "Reference", show=False),
        Binding("f4", "show_settings", "Settings", show=False),
        Binding("f6", "show_progress", "Progress", show=False),
        Binding("space", "press_focused", "Press", show=False),
        Binding("ctrl+t", "cycle_theme", "Theme", show=False),
        Binding("ctrl+b", "cycle_transparency", "Background", show=False),
        Binding("ctrl+q", "quit", "Quit", show=False),
    ]

    def __init__(
        self,
        data_dir: Path,
        *,
        db_path: Path | None = None,
        locale: str | None = None,
    ) -> None:
        super().__init__()
        self.data_dir = Path(data_dir)
        self.database = Database(db_path or config.database_path())
        self.settings = SettingsStore(self.database)
        #: Bumped whenever the distribution filter changes, so open screens can
        #: rebuild themselves when the settings are closed again.
        self.filter_version = 0
        self.progress = ProgressStore(self.database)
        self.repository = ContentRepository(
            self.data_dir, extra_lesson_dirs=(config.user_lessons_dir(),)
        )
        if locale in config.LOCALES:
            self.settings.locale = locale
        self.translator = Translator(self.data_dir, self.settings.locale)
        self.safety = SafetyScanner.from_data(self.data_dir)
        self.reference = self.repository.reference_data()
        self.ai = AIService(
            self.repository,
            self.settings,
            lessons_dir=config.user_lessons_dir(),
            on_created=self._reload_content,
        )
        self.sandboxes = SandboxStore(config.snapshots_dir())

    # ------------------------------------------------------------------ basics
    @property
    def locale(self) -> str:
        return self.translator.locale

    def t(self, key: str, /, **params: object) -> str:
        return self.translator.t(key, **params)

    def icon(self, name: str) -> str:
        style = self.settings.glyphs if self.settings.glyphs in ICONS else "unicode"
        return ICONS[style].get(name, "·")

    def on_mount(self) -> None:
        self.title = self.t("app.title")
        self.sub_title = self.t("app.tagline")
        self.register_theme(MONOCHROME_THEME)
        if no_color_requested():
            # https://no-color.org: honour the environment without overwriting
            # the stored preference.
            self.theme = MONOCHROME_THEME.name
        elif self.settings.theme in self.available_themes:
            self.theme = self.settings.theme
        self.apply_transparency()
        self.push_screen(HomeScreen())
        if not self.settings.is_set("locale"):
            # First start: English is the fallback, but ask explicitly.
            self.push_screen(LanguageScreen())

    def push_screen(self, screen, callback=None, *, wait_for_dismiss: bool = False):  # type: ignore[override]
        """Give every new screen the current background mode."""
        if isinstance(screen, Screen):
            self._apply_transparency_to(screen)
        return super().push_screen(screen, callback, wait_for_dismiss=wait_for_dismiss)  # type: ignore[call-overload]

    def on_unmount(self) -> None:
        self.translator.flush_missing_log()
        self.database.close()

    # ------------------------------------------------------------------ actions
    def _current_screen_type(self):
        return type(self.screen)

    def action_show_path(self) -> None:
        if self._current_screen_type() is not PathScreen:
            self.push_screen(PathScreen())

    def action_show_reference(self) -> None:
        if self._current_screen_type() is not ReferenceScreen:
            self.push_screen(ReferenceScreen())

    def action_show_settings(self) -> None:
        if self._current_screen_type() is not SettingsScreen:
            self.push_screen(SettingsScreen())

    def action_show_help(self) -> None:
        if self._current_screen_type() is not HelpScreen:
            self.push_screen(HelpScreen())

    def action_show_progress(self) -> None:
        if self._current_screen_type() is not ProgressScreen:
            self.push_screen(ProgressScreen())

    # --------------------------------------------------------------- appearance
    @property
    def transparency_class(self) -> str:
        return f"transparency-{self.settings.transparency}"

    def _apply_transparency_to(self, screen: Screen) -> None:
        for mode in TRANSPARENCIES:
            screen.remove_class(f"transparency-{mode}")
        screen.add_class(self.transparency_class)

    def apply_transparency(self) -> None:
        for screen in self.screen_stack:
            self._apply_transparency_to(screen)
        # In transparent mode the widgets use the terminal's own background
        # (`ansi_default`). Textual would otherwise convert that ANSI colour to
        # the RGB of its ANSI theme — a near-black #0c0c0c — so the app would
        # still paint a solid rectangle. With ANSI colours left untouched the
        # terminal receives "default background" (49) and shows through.
        self.ansi_color = self.settings.transparency == "full"

    @staticmethod
    def theme_label(name: str) -> str:
        return name.replace("-", " ").title()

    def set_theme(self, name: str) -> None:
        if name not in self.available_themes:
            return
        self.theme = name
        self.settings.set("theme", name)
        self.notify(self.t("settings.theme_changed", name=self.theme_label(name)))

    def cycle_theme(self) -> None:
        names = list(self.available_themes)
        if not names:
            return
        current = self.theme
        index = names.index(current) if current in names else -1
        self.set_theme(names[(index + 1) % len(names)])

    def set_transparency(self, mode: str) -> None:
        if mode not in TRANSPARENCIES:
            return
        self.settings.set("transparency", mode)
        self.apply_transparency()
        self.notify(
            self.t("settings.transparency_changed", name=self.t(f"settings.transparency_{mode}"))
        )

    def cycle_transparency(self) -> None:
        current = self.settings.transparency
        index = TRANSPARENCIES.index(current)
        self.set_transparency(TRANSPARENCIES[(index + 1) % len(TRANSPARENCIES)])

    # ------------------------------------------------------------------ actions
    def action_press_focused(self) -> None:
        """Space activates the focused button, like in every other application."""
        focused = self.focused
        if isinstance(focused, Button):
            focused.press()

    def action_cycle_theme(self) -> None:
        self.cycle_theme()

    def action_cycle_transparency(self) -> None:
        self.cycle_transparency()

    def get_system_commands(self, screen: Screen):
        """Add the app's main destinations to the Ctrl+P command palette."""
        yield from super().get_system_commands(screen)
        yield SystemCommand(self.t("palette.lessons"), self.t("palette.lessons_help"), self.action_show_path)
        yield SystemCommand(self.t("palette.reference"), self.t("palette.reference_help"), self.action_show_reference)
        yield SystemCommand(self.t("palette.progress"), self.t("palette.progress_help"), self.action_show_progress)
        yield SystemCommand(self.t("palette.settings"), self.t("palette.settings_help"), self.action_show_settings)
        yield SystemCommand(self.t("palette.help"), self.t("palette.help_help"), self.action_show_help)
        yield SystemCommand(self.t("palette.theme"), self.t("palette.theme_help"), self.action_cycle_theme)
        yield SystemCommand(
            self.t("palette.transparency"),
            self.t("palette.transparency_help"),
            self.action_cycle_transparency,
        )

    # ------------------------------------------------------------------- locale
    def set_locale(self, locale: str) -> None:
        if locale not in config.LOCALES or locale == self.translator.locale:
            return
        self.translator.set_locale(locale)
        self.settings.locale = locale
        self.title = self.t("app.title")
        self.sub_title = self.t("app.tagline")
        for screen in self.screen_stack:
            screen.post_message(LocaleChanged(locale))

    def apply_density(self) -> None:
        for screen in self.screen_stack:
            screen.remove_class("comfortable", "compact")
            screen.add_class(self.settings.density)

    def _reload_content(self, _lesson: Lesson | None = None) -> None:
        """Pick up content that was written while the app is running."""
        self.repository.reload()
        self.reference = self.repository.reference_data()

    def next_lesson_for_user(self) -> Lesson | None:
        """First visible lesson that is not completed yet, if any."""
        difficulty = self.settings.difficulty
        for lesson in self.visible_lessons():
            if difficulty not in ("all", lesson.level):
                continue
            if self.progress.lesson_status(lesson.id) != COMPLETED:
                return lesson
        return None

    # -------------------------------------------------------------------- system
    @property
    def system(self) -> str:
        """Distribution selected in the settings."""
        return self.settings.system

    def visible_lessons(self) -> tuple[Lesson, ...]:
        """Lessons that apply to the selected distribution."""
        return self.repository.lessons_for(self.system)

    def visible_lessons_by_module(self) -> list[tuple[Module, list[Lesson]]]:
        return self.repository.lessons_by_module(self.system)

    def visible_task_index(self) -> dict[str, tuple[str, ...]]:
        return {lesson.id: lesson.task_ids for lesson in self.visible_lessons()}

    def set_system(self, system: str) -> None:
        """Show the lessons of another distribution."""
        if system not in config.SYSTEMS or system == self.system:
            return
        self.settings.set("system", system)
        self.filter_version += 1
        self.notify(self.t("settings.system_changed", name=self.t(f"system.{system}")))

    # ------------------------------------------------------------------ sandbox
    def _environment(self, lesson: Lesson):
        fixture = load_fixture(self.data_dir, lesson.environment.base)
        return merge_environment(
            fixture,
            cwd=lesson.environment.cwd,
            entries=list(lesson.environment.entries),
            pacman=lesson.environment.pacman,
            packages=lesson.environment.packages,
        )

    def session_from_snapshot(self, lesson: Lesson, snapshot: dict) -> SandboxSession | None:
        """Restore a saved session, or return ``None`` if the snapshot is corrupt."""
        merged = self._environment(lesson)
        try:
            session = SandboxSession.restore(
                snapshot,
                system=merged.system,
                msg=self.translator.t,
                safety=self.safety,
                reference=self.reference,
                use_real_man=self.settings.use_real_man,
                ai=self.ai,
            )
        except Exception:  # noqa: BLE001 - a corrupt snapshot must not block practice
            return None
        session.locale = self.locale
        return session

    def session_for(self, lesson: Lesson, *, fresh: bool = False) -> SandboxSession:
        """Build (or restore) the practice session of a lesson."""
        if not fresh:
            snapshot = self.sandboxes.load(lesson.id)
            if snapshot is not None:
                session = self.session_from_snapshot(lesson, snapshot)
                if session is not None:
                    return session
                self.sandboxes.delete(lesson.id)
        merged = self._environment(lesson)
        vfs = build_vfs(merged)
        session = SandboxSession(
            vfs,
            cwd=merged.cwd,
            system=merged.system,
            sim_state=sim_state_from(merged),
            msg=self.translator.t,
            safety=self.safety,
            reference=self.reference,
            use_real_man=self.settings.use_real_man,
            ai=self.ai,
        )
        session.locale = self.locale
        return session

    def mark_task(self, lesson: Lesson, task, solved: bool) -> None:
        """Record an attempt and complete the lesson when everything is solved."""
        self.progress.record_attempt(lesson.id, task.id, solved)
        self.progress.touch_lesson(lesson.id)
        if solved and all(
            self.progress.task_state(lesson.id, candidate.id).solved for candidate in lesson.tasks
        ):
            self.progress.complete_lesson(lesson.id)


def build_app(data_dir: Path, *, db_path: Path | None = None, locale: str | None = None) -> LinuxShellApp:
    """Factory used by the CLI and tests."""
    return LinuxShellApp(data_dir, db_path=db_path, locale=locale)


__all__ = ["LinuxShellApp", "build_app", "__version__"]
