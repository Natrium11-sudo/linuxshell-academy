"""First-run language chooser."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Button, Header, Static

from .base import AppScreen


class LanguageScreen(AppScreen):
    """Ask for the interface language on the very first start."""

    BINDINGS = [
        Binding("1", "choose_locale('en')", "English", show=False),
        Binding("2", "choose_locale('de')", "Deutsch", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self.tr("language.title"), classes="title")
        yield Static(self.tr("language.body"), classes="panel")
        with Horizontal(id="language-actions"):
            yield Button(self.tr("language.english"), id="lang-en", variant="primary")
            yield Button(self.tr("language.german"), id="lang-de")
        yield self.hints("keys.language")

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one("#lang-en", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "lang-de":
            self.choose("de")
        elif event.button.id == "lang-en":
            self.choose("en")

    def action_choose_locale(self, locale: str) -> None:
        self.choose(locale)

    def action_back(self) -> None:
        # Escape picks the language that is already active.
        self.choose(self.arch.locale)

    def choose(self, locale: str) -> None:
        # Persist even when the chosen locale equals the current default, so
        # the chooser does not appear again on the next start.
        self.arch.settings.locale = locale
        self.arch.set_locale(locale)
        self.arch.pop_screen()
