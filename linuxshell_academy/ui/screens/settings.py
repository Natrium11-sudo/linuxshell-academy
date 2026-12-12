"""Settings: language, appearance, transparency, difficulty and about."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.events import Key
from textual.widgets import Button, Input, Select, Static, Switch

from ... import __version__
from ...config import DENSITIES, DIFFICULTIES, GLYPH_STYLES, LOCALE_LABELS, LOCALES, SYSTEMS, THEMES, TRANSPARENCIES
from .base import AppScreen


class ValueSelect(Select):
    """Select that keeps the usual list navigation.

    Up/Down move to the previous/next field exactly like Tab (Textual would
    open the option list on any arrow key, which made the settings feel like a
    trap), Left/Right change the value in place and Enter still opens the full
    list.
    """

    BINDINGS = [
        Binding("up", "move(-1)", "", show=False),
        Binding("down", "move(1)", "", show=False),
        Binding("left", "step(-1)", "", show=False),
        Binding("right", "step(1)", "", show=False),
    ]

    def __init__(self, options: Any, **kwargs: Any) -> None:
        super().__init__(options, **kwargs)
        self._values = [value for _prompt, value in options]

    def action_move(self, direction: int) -> None:
        """Leave the field, exactly like Shift+Tab / Tab."""
        if direction < 0:
            self.screen.focus_previous()
        else:
            self.screen.focus_next()

    def action_step(self, direction: int) -> None:
        if self.expanded or not self._values:
            return
        try:
            index = self._values.index(self.value)
        except ValueError:
            index = 0
        self.value = self._values[(index + direction) % len(self._values)]


class SettingsScreen(AppScreen):
    """All user-facing options, applied immediately and stored locally."""

    CONTENT_SCROLL = "#settings-form"

    def compose(self) -> ComposeResult:
        settings = self.arch.settings
        available = set(self.arch.available_themes)
        themes = [name for name in THEMES if name in available]
        themes += sorted(available - set(themes))
        with VerticalScroll(id="settings-form"):
            yield Static(self.tr("settings.title"), classes="title")

            yield Static(self.tr("settings.language"), classes="section")
            yield ValueSelect(
                [(LOCALE_LABELS[code], code) for code in LOCALES],
                value=settings.locale,
                allow_blank=False,
                id="set-language",
            )
            yield Static(self.tr("settings.language_note"), classes="note")

            yield Static(self.tr("settings.appearance"), classes="section")
            yield Static(self.tr("settings.theme"), classes="field-label")
            yield ValueSelect(
                [(self.arch.theme_label(name), name) for name in themes],
                value=settings.theme if settings.theme in themes else themes[0],
                allow_blank=False,
                id="set-theme",
            )
            yield Static(self.tr("settings.transparency"), classes="field-label")
            yield ValueSelect(
                [(self.tr(f"settings.transparency_{mode}"), mode) for mode in TRANSPARENCIES],
                value=settings.transparency,
                allow_blank=False,
                id="set-transparency",
            )
            yield Static(self.tr("settings.transparency_note"), classes="note")
            yield Static(self.tr("settings.density"), classes="field-label")
            yield ValueSelect(
                [(self.tr(f"settings.density_{value}"), value) for value in DENSITIES],
                value=settings.density,
                allow_blank=False,
                id="set-density",
            )
            yield Static(self.tr("settings.glyphs"), classes="field-label")
            yield ValueSelect(
                [(self.tr(f"settings.glyphs_{value}"), value) for value in GLYPH_STYLES],
                value=settings.glyphs,
                allow_blank=False,
                id="set-glyphs",
            )

            yield Static(self.tr("settings.learning"), classes="section")
            yield Static(self.tr("settings.system"), classes="field-label")
            yield ValueSelect(
                [(self.tr(f"system.{system}"), system) for system in SYSTEMS],
                value=settings.system,
                allow_blank=False,
                id="set-system",
            )
            yield Static(self.tr("settings.system_note"), classes="note")
            yield Static(self.tr("settings.difficulty"), classes="field-label")
            yield ValueSelect(
                [(self.tr("settings.difficulty_all"), "all")]
                + [
                    (self.tr(f"app.level.{value}"), value)
                    for value in DIFFICULTIES
                    if value != "all"
                ],
                value=settings.difficulty,
                allow_blank=False,
                id="set-difficulty",
            )
            yield Static(self.tr("settings.man"), classes="field-label")
            yield Switch(value=settings.use_real_man, id="set-man")
            yield Static(self.tr("settings.font_note"), classes="note")

            yield Static(self.tr("settings.ai"), classes="section")
            yield Static(self.tr("settings.ai_enabled"), classes="field-label")
            yield Switch(value=settings.ai_enabled, id="set-ai")
            yield Static(self.tr("settings.ai_base_url"), classes="field-label")
            yield Input(value=settings.ai_base_url, id="set-ai-url", placeholder="https://api.openai.com/v1")
            yield Static(self.tr("settings.ai_model"), classes="field-label")
            yield Input(value=settings.ai_model, id="set-ai-model", placeholder="gpt-4o-mini")
            yield Static(self.tr("settings.ai_api_key"), classes="field-label")
            yield Input(value=settings.ai_api_key, id="set-ai-key", password=True)
            yield Static(self.tr("settings.ai_note"), classes="note")

            yield Static(self.tr("settings.about"), classes="section")
            yield Static(self.tr("settings.version", version=__version__), classes="note")
            yield Static(
                self.tr("settings.data_dir", path=self.arch.data_dir),
                classes="note path-note",
                markup=False,
            )
            yield Static(
                self.tr("settings.db_path", path=self.arch.database.path),
                classes="note path-note",
                markup=False,
            )
            yield Static(self.tr("settings.offline"), classes="note")

            with Horizontal(id="settings-actions"):
                yield Button(self.tr("app.button.back"), id="btn-back")
            yield self.hints("keys.settings")

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#set-language", Select).focus()

    def on_key(self, event: Key) -> None:
        """Up/Down walk through the switches and buttons like Tab does."""
        if event.key not in ("up", "down") or not isinstance(self.focused, (Switch, Button, Input)):
            return
        event.stop()
        if event.key == "up":
            self.focus_previous()
        else:
            self.focus_next()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.value is None or event.value is Select.BLANK:
            return
        value = str(event.value)
        select_id = event.select.id
        if select_id == "set-language":
            if value != self.arch.locale:
                self.arch.set_locale(value)
                self.notify(self.tr("settings.saved"))
        elif select_id == "set-theme":
            if value in self.arch.available_themes:
                self.arch.set_theme(value)
        elif select_id == "set-transparency":
            self.arch.set_transparency(value)
        elif select_id == "set-density":
            self.arch.settings.set("density", value)
            for screen in self.arch.screen_stack:
                screen.remove_class("comfortable", "compact")
                screen.add_class(value)
            self.notify(self.tr("settings.saved"))
        elif select_id == "set-glyphs":
            self.arch.settings.set("glyphs", value)
            self.notify(self.tr("settings.saved"))
        elif select_id == "set-system":
            self.arch.set_system(value)
        elif select_id == "set-difficulty":
            self.arch.settings.set("difficulty", value)
            self.notify(self.tr("settings.saved"))

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if event.switch.id == "set-man":
            self.arch.settings.set("use_real_man", "true" if event.value else "false")
            self.arch.reference = self.arch.repository.reference_data()
        elif event.switch.id == "set-ai":
            self.arch.settings.set("ai_enabled", "true" if event.value else "false")
        else:
            return
        self.notify(self.tr("settings.saved"))

    def on_input_changed(self, event: Input.Changed) -> None:
        """Store the assistant's endpoint, model and key as they are typed."""
        key = {
            "set-ai-url": "ai_base_url",
            "set-ai-model": "ai_model",
            "set-ai-key": "ai_api_key",
        }.get(event.input.id or "")
        if key is not None:
            self.arch.settings.set(key, event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-back":
            self.action_back()
