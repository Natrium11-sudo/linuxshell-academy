"""Headless UI smoke test: every screen mounts, practice solves a task."""

from __future__ import annotations

from pathlib import Path

from textual.widgets import Button, Input, OptionList, Select, Switch, Tree

from linuxshell_academy.app import LinuxShellApp
from linuxshell_academy.sandbox.safety import SafetyPattern
from linuxshell_academy.sandbox.snapshots import SandboxStore
from linuxshell_academy.storage.db import Database
from linuxshell_academy.storage.settings import SettingsStore
from linuxshell_academy.ui.screens.help import HelpScreen
from linuxshell_academy.ui.screens.home import HomeScreen
from linuxshell_academy.ui.screens.lesson import LessonScreen
from linuxshell_academy.ui.screens.path import PathScreen
from linuxshell_academy.ui.screens.practice import PracticeScreen, ShellInput
from linuxshell_academy.ui.screens.progress import ProgressScreen
from linuxshell_academy.ui.screens.quiz import QuizScreen
from linuxshell_academy.ui.screens.reference import ReferenceScreen
from linuxshell_academy.ui.screens.safety import ConfirmScreen, SafetyScreen
from linuxshell_academy.ui.screens.settings import SettingsScreen

DATA = Path(__file__).resolve().parents[1] / "data"


def seed_locale(db_path: Path, locale: str = "en") -> None:
    database = Database(db_path)
    try:
        SettingsStore(database).locale = locale
    finally:
        database.close()


async def test_first_start_asks_for_language(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)) as pilot:
        assert type(app.screen).__name__ == "LanguageScreen"
        app.screen.query_one("#lang-de", Button).press()
        await pilot.pause()
        assert type(app.screen).__name__ == "HomeScreen"
        assert app.locale == "de"
    reopened = Database(db_path)
    try:
        assert SettingsStore(reopened).locale == "de"
    finally:
        reopened.close()


async def test_full_navigation_and_first_solution(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)) as pilot:
        assert type(app.screen).__name__ == "HomeScreen"

        app.action_show_path()
        await pilot.pause()
        assert len(app.screen.query_one("#path-tree").root.children) == 9

        lesson = app.repository.lesson("filesystem_01")
        app.push_screen(LessonScreen(lesson))
        await pilot.pause()
        app.push_screen(PracticeScreen(lesson, 0))
        await pilot.pause()

        field = app.screen.query_one("#command")
        field.focus()
        field.value = "pwd"
        await pilot.press("enter")
        await pilot.pause()
        assert app.progress.task_state("filesystem_01", "task_1").solved is True

        # A wrong command does not mark anything but does count as an attempt.
        field.value = "ls /nope"
        await pilot.press("enter")
        await pilot.pause()
        assert app.progress.task_state("filesystem_01", "task_1").solved is True

        # F6 is the keyboard route to the next task.
        await pilot.press("f6")
        await pilot.pause()
        field = app.screen.query_one("#command")
        field.value = "cd projects"
        await pilot.press("enter")
        await pilot.pause()
        assert app.progress.task_state("filesystem_01", "task_2").solved is True

        app.action_show_reference()
        await pilot.pause()
        assert app.screen.query_one("#reference-list").option_count >= 20

        app.action_show_settings()
        await pilot.pause()
        app.set_locale("de")
        await pilot.pause()
        assert app.locale == "de"
        assert app.t("app.menu.lessons") == "Lektionen"

        app.push_screen(ProgressScreen())
        await pilot.pause()
        app.push_screen(QuizScreen(lesson))
        await pilot.pause()
        assert len(app.screen.query_one("#quiz-options").children) >= 2
        app.push_screen(HelpScreen())
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert type(app.screen).__name__ == "QuizScreen"


async def test_keyboard_only_navigation_and_appearance(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 24)) as pilot:
        assert app.screen.has_class("transparency-solid")
        assert len(app.screen.query_one("#home-menu").children) == 7

        # Number shortcuts reach every destination without a mouse.
        await pilot.press("1")
        await pilot.pause()
        assert isinstance(app.screen, PathScreen)
        assert app.screen.query_one("#path-tree").has_focus

        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("c")
        await pilot.pause()
        assert isinstance(app.screen, LessonScreen)

        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("2")
        await pilot.pause()
        assert isinstance(app.screen, ReferenceScreen)
        await pilot.press("down")
        await pilot.pause()
        assert app.screen.query_one("#reference-list").has_focus

        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("4")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        assert app.focused is not None and app.focused.id == "set-language"
        select = app.screen.query_one("#set-transparency", Select)
        assert select.value == "solid"

        # Appearance changes apply immediately and survive a restart.
        app.set_transparency("full")
        await pilot.pause()
        assert app.screen.has_class("transparency-full")
        assert not app.screen.has_class("transparency-solid")
        assert app.screen.styles.background.ansi == -1

        previous_theme = app.theme
        await pilot.press("ctrl+t")
        await pilot.pause()
        assert app.theme != previous_theme
        assert app.settings.theme == app.theme
        app.exit()

    reopened = Database(db_path)
    try:
        assert SettingsStore(reopened).transparency == "full"
    finally:
        reopened.close()


async def test_quiz_can_be_answered_with_number_keys(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)) as pilot:
        lesson = app.repository.lesson("filesystem_01")
        assert lesson.quiz
        app.push_screen(QuizScreen(lesson))
        await pilot.pause()
        await pilot.press("1")
        await pilot.pause()
        assert app.screen.answered is True
        assert app.screen.query_one("#quiz-options").disabled is True
        assert app.screen.query_one("#btn-next", Button).display is True
        await pilot.press("n")
        await pilot.pause()


async def test_every_lesson_solves_in_the_practice_screen(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(100, 34)) as pilot:
        assert app.repository.errors == []
        for lesson in app.repository.lessons:
            app.push_screen(PracticeScreen(lesson, 0))
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, PracticeScreen)
            for index, task in enumerate(lesson.tasks):
                for command in task.solution.commands:
                    screen.session.run(command)
                assert screen.evaluate(announce=False) is True, f"{lesson.id}/{task.id}"
                if index + 1 < len(lesson.tasks):
                    screen.action_next_task()
                    await pilot.pause()
            app.pop_screen()
            await pilot.pause()


async def test_reset_task_restores_the_environment_of_the_task_start(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(100, 34)) as pilot:
        lesson = app.repository.lesson("filesystem_01")
        assert lesson is not None
        app.push_screen(PracticeScreen(lesson, 1))
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, PracticeScreen)

        field = screen.query_one("#command", ShellInput)
        field.value = "cd projects"
        await pilot.press("enter")
        await pilot.pause()
        assert screen.session.cwd == "/home/learner/projects"

        await pilot.press("f7")
        await pilot.pause()
        assert screen.session.cwd == "/home/learner"


async def test_path_search_filters_by_title(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)) as pilot:
        app.action_show_path()
        await pilot.pause()
        search = app.screen.query_one("#path-search", Input)
        search.value = "sudo"
        await pilot.pause()

        def leaves(node):
            for child in node.children:
                if child.data:
                    yield child.data
                yield from leaves(child)

        tree = app.screen.query_one("#path-tree", Tree)
        assert list(leaves(tree.root)) == ["permissions_02"]


async def test_no_color_environment_uses_the_monochrome_theme(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)):
        assert app.theme == "monochrome"
        # The stored preference must survive; removing NO_COLOR restores it.
        assert app.settings.theme == "textual-dark"


async def test_settings_persist_across_restart(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    first = LinuxShellApp(DATA, db_path=db_path)
    async with first.run_test(size=(100, 34)) as pilot:
        first.action_show_settings()
        await pilot.pause()
        first.set_locale("de")
        first.settings.set("density", "compact")
        await pilot.pause()
        first.exit()

    second = LinuxShellApp(DATA, db_path=db_path)
    async with second.run_test(size=(100, 34)):
        assert second.locale == "de"
        assert second.settings.density == "compact"
        second.exit()


async def test_tab_leaves_an_empty_command_line_for_the_buttons(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(100, 34)) as pilot:
        lesson = app.repository.lesson("filesystem_01")
        app.push_screen(PracticeScreen(lesson, 0))
        await pilot.pause()
        assert app.screen.query_one("#command", ShellInput).has_focus

        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, Button)
        assert app.focused.id == "btn-check"

        # Shift+Tab walks back to the command line without a mouse.
        await pilot.press("shift+tab")
        await pilot.pause()
        assert app.screen.query_one("#command", ShellInput).has_focus


async def test_space_types_in_the_input_and_presses_the_focused_button(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(100, 34)) as pilot:
        lesson = app.repository.lesson("filesystem_01")
        app.push_screen(PracticeScreen(lesson, 0))
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, PracticeScreen)

        field = screen.query_one("#command", ShellInput)
        field.value = "pwd"
        await pilot.press("enter")
        await pilot.pause()
        assert app.progress.task_state("filesystem_01", "task_1").solved is True

        # The space bar is still an ordinary character in the command line.
        await pilot.press("space")
        await pilot.pause()
        assert field.value == " "

        # But on a focused button it presses it, like everywhere else.
        screen.last_feedback = ""
        app.set_focus(screen.query_one("#btn-check", Button))
        await pilot.press("space")
        await pilot.pause()
        assert screen.last_feedback


async def test_page_keys_scroll_the_lesson_text(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(80, 24)) as pilot:
        lesson = app.repository.lesson("basics_01")
        app.push_screen(LessonScreen(lesson))
        await pilot.pause()
        body = app.screen.query_one("#lesson-body")
        assert body.scroll_offset.y == 0

        await pilot.press("pagedown")
        await pilot.pause()
        assert body.scroll_offset.y > 0

        await pilot.press("pageup")
        await pilot.pause()
        assert body.scroll_offset.y == 0

        # The scroll pane is part of the focus chain, so arrows work too.
        body.focus()
        await pilot.pause()
        assert body.has_focus
        await pilot.press("down")
        await pilot.pause()
        assert body.scroll_offset.y > 0


async def test_reference_previews_with_arrows_and_scrolls_with_page_keys(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 24)) as pilot:
        app.action_show_reference()
        await pilot.pause()
        screen = app.screen
        first = screen.selected
        assert first

        screen.query_one("#reference-list", OptionList).focus()
        await pilot.press("down")
        await pilot.pause()
        assert screen.selected != first

        detail = screen.query_one("#reference-detail")
        assert detail.scroll_offset.y == 0
        screen.query_one("#reference-search", Input).focus()
        await pilot.press("pagedown")
        await pilot.pause()
        assert detail.scroll_offset.y > 0


async def test_focus_returns_after_leaving_the_practice_screen(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(80, 24)) as pilot:
        lesson = app.repository.lesson("filesystem_01")
        app.push_screen(LessonScreen(lesson))
        await pilot.pause()
        await pilot.press("p")
        await pilot.pause()
        assert isinstance(app.screen, PracticeScreen)

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, LessonScreen)
        assert app.focused is not None


async def test_quiz_recovers_after_answering_and_keeps_buttons_on_screen(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 24)) as pilot:
        app.push_screen(QuizScreen(app.repository.lesson("filesystem_01")))
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, QuizScreen)

        # Every action button stays reachable with the keyboard.
        for button in screen.query("#quiz-actions Button"):
            assert button.region.y + button.region.height <= app.screen.size.height

        await pilot.press("1")
        await pilot.pause()
        assert screen.answered is True
        assert app.focused is not None and app.focused.id == "btn-next"

        await pilot.press("n")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, QuizScreen)
        assert screen.index == 1
        assert screen.answered is False
        assert screen.selected is None
        assert screen.query_one("#btn-next", Button).display is False
        assert screen.query_one("#quiz-options").has_focus

        # The number keys answer the next question as well.
        await pilot.press("2")
        await pilot.pause()
        assert screen.answered is True


async def test_safety_dialog_scrolls_and_closes_with_enter(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    long_text = "A very long explanation of the risk. " * 40
    pattern = SafetyPattern(
        id="rm_rf_root",
        pattern="rm -rf /",
        severity="block",
        title={"en": "Recursive delete", "de": "Rekursives Löschen"},
        why={"en": long_text, "de": long_text},
        safer={"en": "Restore from backup.", "de": "Aus dem Backup wiederherstellen."},
    )
    async with app.run_test(size=(80, 24)) as pilot:
        app.push_screen(SafetyScreen(pattern))
        await pilot.pause()
        pane = app.screen.query_one("#safety-scroll")
        assert app.focused is pane
        await pilot.press("pagedown")
        await pilot.pause()
        assert pane.scroll_offset.y > 0

        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)


async def test_reference_escape_clears_the_search_before_leaving(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 24)) as pilot:
        app.action_show_reference()
        await pilot.pause()
        search = app.screen.query_one("#reference-search", Input)
        search.value = "pacman"
        await pilot.pause()

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ReferenceScreen)
        assert search.value == ""

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)


async def test_focused_button_in_a_cramped_row_is_scrolled_into_view(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(80, 24)) as pilot:
        app.push_screen(PracticeScreen(app.repository.lesson("basics_01"), 0))
        await pilot.pause()
        row = app.screen.query_one("#practice-buttons")
        await pilot.press("tab")
        await pilot.pause()

        # Tab through the whole row: the last button is wider than the terminal.
        for _ in range(4):
            await pilot.press("tab")
            await pilot.pause()
        back = app.focused
        assert back is not None and back.id == "btn-back"
        assert 0 <= back.region.x
        assert back.region.x + back.region.width <= app.screen.size.width
        assert row.scroll_offset.x > 0


async def test_settings_change_values_with_arrow_keys(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 24)) as pilot:
        app.action_show_settings()
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SettingsScreen)

        # Transparency: one arrow key changes the mode, no menu needed.
        transparency = screen.query_one("#set-transparency", Select)
        transparency.focus()
        await pilot.pause()
        assert transparency.value == "solid"
        await pilot.press("right")
        await pilot.pause()
        assert transparency.value == "panels"
        assert screen.has_class("transparency-panels")
        await pilot.press("right")
        await pilot.pause()
        assert transparency.value == "full"
        assert app.settings.transparency == "full"
        assert screen.styles.background.ansi == -1
        assert app.focused is transparency

        # Enter still opens the complete list, Escape closes it again.
        await pilot.press("enter")
        await pilot.pause()
        assert transparency.expanded is True
        await pilot.press("escape")
        await pilot.pause()
        assert transparency.expanded is False
        assert app.focused is transparency

        # Language: a single arrow key switches and keeps the focus on the field.
        language = screen.query_one("#set-language", Select)
        language.focus()
        await pilot.pause()
        await pilot.press("right")
        await pilot.pause()
        assert app.locale == "de"
        assert isinstance(app.screen, SettingsScreen)
        assert app.focused is not None and app.focused.id == "set-language"
        assert app.screen.query_one("#set-language", Select).value == "de"

        # Up/Down leave the field instead of trapping the keyboard in it.
        language = app.screen.query_one("#set-language", Select)
        language.focus()
        await pilot.pause()
        await pilot.press("down")
        await pilot.pause()
        assert app.focused is not None and app.focused.id == "set-theme"
        await pilot.press("up")
        await pilot.pause()
        assert app.focused is not None and app.focused.id == "set-language"

        # The other selectors cycle the same way.
        for select_id, expected in (("set-density", "compact"), ("set-glyphs", "ascii")):
            select = app.screen.query_one(f"#{select_id}", Select)
            select.focus()
            await pilot.pause()
            await pilot.press("right")
            await pilot.pause()
            assert select.value == expected, select_id


async def test_transparent_mode_leaves_no_opaque_background(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    app.sandboxes = SandboxStore(tmp_path / "sandboxes")
    async with app.run_test(size=(100, 34)) as pilot:
        app.set_transparency("full")
        await pilot.pause()

        def opaque(widget) -> bool:
            background = widget.styles.background
            if background.ansi == -1:
                return False
            return getattr(background, "a", 0) != 0

        def assert_transparent(screen) -> None:
            for widget in screen.walk_children(with_self=True):
                # The cursor marker keeps its accent tint on purpose.
                if "-highlight" in widget.classes:
                    continue
                assert not opaque(widget), f"{type(widget).__name__}#{widget.id} is opaque"

        assert app.screen.styles.background.ansi == -1
        assert_transparent(app.screen)

        app.push_screen(ConfirmScreen("Reset?"))
        await pilot.pause()
        dialog = app.screen.query_one("#confirm-dialog")
        assert dialog.styles.background.ansi == -1

        app.pop_screen()
        await pilot.pause()
        app.push_screen(PracticeScreen(app.repository.lesson("basics_01"), 0))
        await pilot.pause()
        assert app.screen.query_one("#terminal").styles.background.ansi == -1
        assert_transparent(app.screen)


async def test_transparent_mode_sends_default_background_to_the_terminal(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(60, 20)) as pilot:
        app.set_transparency("solid")
        await pilot.pause()
        assert app.ansi_color is False

        app.set_transparency("full")
        await pilot.pause()
        # Textual would otherwise turn the ANSI default background into the
        # RGB of its ANSI theme (#0c0c0c), so the app would stay black.
        assert app.ansi_color is True
        update = app.screen._compositor.render_full_update()  # type: ignore[attr-defined]
        ansi = update.render_segments(app.console)  # type: ignore[attr-defined]
        assert "\x1b[49m" in ansi
        assert "48;2;12;12;12" not in ansi

        app.set_transparency("panels")
        await pilot.pause()
        assert app.ansi_color is False
        assert app.settings.transparency == "panels"


async def test_ai_settings_are_keyboard_operable(tmp_path) -> None:
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(80, 30)) as pilot:
        app.action_show_settings()
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SettingsScreen)
        assert app.settings.ai_enabled is False

        toggle = screen.query_one("#set-ai", Switch)
        toggle.focus()
        await pilot.pause()
        await pilot.press("space")
        await pilot.pause()
        assert app.settings.ai_enabled is True

        model = screen.query_one("#set-ai-model", Input)
        model.focus()
        await pilot.pause()
        for key in "test":
            await pilot.press(key)
        await pilot.pause()
        assert app.settings.ai_model == "test"

        # Up/Down leave a text field instead of doing nothing.
        await pilot.press("down")
        await pilot.pause()
        assert app.focused is not None and app.focused.id == "set-ai-key"


async def test_distribution_setting_filters_the_learning_path(tmp_path) -> None:
    """The distribution chosen in the settings decides which lessons appear."""
    db_path = tmp_path / "state.db"
    seed_locale(db_path)
    app = LinuxShellApp(DATA, db_path=db_path)
    async with app.run_test(size=(100, 34)) as pilot:
        assert app.system == "arch"

        app.action_show_settings()
        await pilot.pause()
        select = app.screen.query_one("#set-system", Select)
        assert select.value == "arch"
        select.value = "fedora"
        await pilot.pause()
        assert app.settings.system == "fedora"

        app.pop_screen()
        await pilot.pause()
        app.action_show_path()
        await pilot.pause()

        tree = app.screen.query_one("#path-tree", Tree)

        def leaf_ids(node) -> set[str]:
            found: set[str] = set()
            for child in node.children:
                if isinstance(child.data, str):
                    found.add(child.data)
                found |= leaf_ids(child)
            return found

        shown = leaf_ids(tree.root)
        assert "dnf_01" in shown
        assert "pacman_01" not in shown
        assert "apt_01" not in shown
        assert "basics_01" in shown
        assert "Fedora" in str(app.screen.query_one("#path-system").content)

    reopened = Database(db_path)
    try:
        assert SettingsStore(reopened).system == "fedora"
    finally:
        reopened.close()
