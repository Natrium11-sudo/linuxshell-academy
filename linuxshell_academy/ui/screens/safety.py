"""Modals: dangerous-command explanation and confirmation dialogs."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Markdown, Static

from ...sandbox.safety import SafetyPattern

if TYPE_CHECKING:  # pragma: no cover
    from ...app import LinuxShellApp


class SafetyScreen(ModalScreen[None]):
    """Explains why a command was blocked, in the active language."""

    BINDINGS = [
        Binding("escape", "close", "", show=False),
        # The explanation has the focus, so Enter dismisses it from anywhere in
        # the dialog without reaching for the mouse.
        Binding("enter", "close", "", show=False),
    ]

    def __init__(self, pattern: SafetyPattern) -> None:
        super().__init__()
        self.pattern = pattern

    def compose(self) -> ComposeResult:
        app = cast("LinuxShellApp", self.app)
        tr = app.t
        locale = app.locale
        title = self.pattern.title.get(locale) if self.pattern.title else self.pattern.id
        why = self.pattern.why.get(locale) if self.pattern.why else ""
        safer = self.pattern.safer.get(locale) if self.pattern.safer else ""
        with Vertical(id="safety-dialog"):
            yield Static(f"[b red]{tr('safety.title')}[/b red]", markup=True)
            # Long explanations must stay readable: the dialog scrolls.
            with VerticalScroll(id="safety-scroll"):
                yield Markdown(
                    f"## {title}\n\n{why}"
                    + (f"\n\n**{tr('safety.safer')}:** {safer}" if safer else "")
                )
            with Horizontal(id="safety-actions"):
                yield Button(tr("safety.dismiss"), id="btn-dismiss", variant="primary")

    def on_mount(self) -> None:
        # Focus the text so arrows and Page Up/Down scroll it right away; Tab
        # reaches the dismiss button and Enter closes from either place.
        self.query_one("#safety-scroll", VerticalScroll).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()

    def action_close(self) -> None:
        self.dismiss()


class ConfirmScreen(ModalScreen[bool]):
    """Yes/no dialog used before destructive UI actions."""

    BINDINGS = [Binding("escape", "cancel", "", show=False)]

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        tr = cast("LinuxShellApp", self.app).t
        with Vertical(id="confirm-dialog"):
            yield Static(self.message, markup=False)
            with Horizontal(id="confirm-actions"):
                yield Button(tr("app.button.confirm"), id="btn-yes", variant="error")
                yield Button(tr("app.button.cancel"), id="btn-no", variant="default")

    def on_mount(self) -> None:
        # Focus the safe choice: Enter cancels, Tab then Enter confirms.
        self.query_one("#btn-no", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "btn-yes")

    def action_cancel(self) -> None:
        self.dismiss(False)
