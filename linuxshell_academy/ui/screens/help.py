"""Help and about screen."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Header, Markdown

from .base import AppScreen


class HelpScreen(AppScreen):
    """Explains how the app works and lists the key bindings."""

    CONTENT_SCROLL = "#help-body"

    def compose(self) -> ComposeResult:
        body = (
            f"# {self.tr('help.title')}\n\n"
            f"{self.tr('help.body')}\n\n"
            f"## {self.tr('help.keys_title')}\n\n"
            f"{self.tr('help.keys')}\n\n"
            f"## {self.tr('help.tips_title')}\n\n"
            f"{self.tr('help.tips')}\n"
        )
        yield Header()
        with VerticalScroll(id="help-body"):
            yield Markdown(body)
        yield self.hints("keys.global")

    def on_mount(self) -> None:
        super().on_mount()
        # Arrow keys and Page Up/Down scroll the text right away.
        self.query_one("#help-body").focus()
