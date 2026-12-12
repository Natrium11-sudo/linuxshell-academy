"""Command reference with search and a detail pane."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.events import Key
from textual.widgets import Header, Input, Markdown, OptionList, Static

from ..format import command_markdown
from .base import AppScreen


class ReferenceScreen(AppScreen):
    """Search commands and read their explanation."""

    BINDINGS = [Binding("slash", "focus_search", "Search", show=False)]

    CONTENT_SCROLL = "#reference-detail"

    def __init__(self, initial: str = "") -> None:
        super().__init__()
        self.initial = initial
        self.selected: str | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self.tr("reference.title"), classes="title")
        yield Input(placeholder=self.tr("reference.search_placeholder"), id="reference-search")
        yield Static(id="reference-count", classes="note")
        yield OptionList(id="reference-list")
        yield VerticalScroll(Markdown(id="reference-text"), id="reference-detail")
        yield self.hints("keys.reference")

    def on_mount(self) -> None:
        super().on_mount()
        search = self.query_one("#reference-search", Input)
        search.value = self.initial
        self.refill(self.initial)
        search.focus()

    def refill(self, query: str) -> None:
        locale = self.arch.locale
        entries = self.arch.repository.search_commands(query, locale)
        options = self.query_one("#reference-list", OptionList)
        options.clear_options()
        self.query_one("#reference-count", Static).update(
            self.tr("reference.results", count=len(entries))
        )
        if not entries:
            options.add_option(self._option(self.tr("reference.empty"), "__empty__"))
            self.selected = None
            self.query_one("#reference-text", Markdown).update(f"*{self.tr('reference.empty')}*")
            return
        for entry in entries:
            options.add_option(self._option(f"{entry.name}  —  {entry.short.get(locale)}", entry.name))
        if self.selected in {entry.name for entry in entries}:
            target = self.selected
        else:
            target = entries[0].name
        self.show(target)
        options.highlighted = next(
            (index for index, entry in enumerate(entries) if entry.name == target), 0
        )

    def _option(self, label: str, identifier: str):
        from textual.widgets.option_list import Option

        return Option(label, id=identifier)

    def show(self, name: str) -> None:
        if name == "__empty__":
            return
        entry = self.arch.repository.command(name)
        if entry is None:
            return
        self.selected = name
        self.query_one("#reference-text", Markdown).update(
            command_markdown(entry, self.arch.locale, self.tr)
        )

    def action_focus_search(self) -> None:
        self.query_one("#reference-search", Input).focus()

    def on_key(self, event: Key) -> None:
        """Arrow navigation and type-to-search, without touching the mouse."""
        search = self.query_one("#reference-search", Input)
        options = self.query_one("#reference-list", OptionList)
        if event.key == "escape" and search.has_focus and search.value:
            # Escape clears the filter before it leaves the screen.
            event.stop()
            search.value = ""
        elif event.key == "down" and search.has_focus:
            if options.option_count:
                options.focus()
            event.stop()
        elif event.is_printable and not search.has_focus and not (event.character or "").isspace():
            search.focus()
            search.value += event.character or ""
            search.cursor_position = len(search.value)
            event.stop()

    def on_input_changed(self, event: Input.Changed) -> None:
        self.refill(event.value)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id:
            self.show(str(event.option_id))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        """Preview the highlighted command, so arrow keys alone are enough."""
        if event.option.id and str(event.option.id) != "__empty__":
            self.show(str(event.option.id))
