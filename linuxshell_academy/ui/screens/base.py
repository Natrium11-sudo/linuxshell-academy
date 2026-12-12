"""Base screen: translation helper, locale refresh and density class."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual.binding import Binding
from textual.css.query import NoMatches
from textual.events import DescendantFocus
from textual.screen import Screen
from textual.widgets import Static

from ...config import TRANSPARENCIES
from ..messages import LocaleChanged

if TYPE_CHECKING:  # pragma: no cover
    from ...app import LinuxShellApp


class AppScreen(Screen):
    """Common behaviour for every screen."""

    BINDINGS = [
        Binding("escape", "back", "", show=False),
        Binding("pageup", "scroll_content(-1)", "", show=False),
        Binding("pagedown", "scroll_content(1)", "", show=False),
    ]

    CONTENT_SCROLL: str | None = None
    """Selector of the pane that Page Up / Page Down scrolls, if any."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._locale_dirty = False
        self._locale_focus: str | None = None

    @property
    def arch(self) -> LinuxShellApp:
        return self.app  # type: ignore[return-value]

    def tr(self, key: str, /, **params: object) -> str:
        return self.arch.t(key, **params)

    def on_mount(self) -> None:
        self.apply_appearance()
        self._seen_filter_version = self.arch.filter_version

    def filter_changed(self) -> bool:
        """True once after the distribution changed while this screen was hidden."""
        current = self.arch.filter_version
        if getattr(self, "_seen_filter_version", current) == current:
            return False
        self._seen_filter_version = current
        return True

    def apply_appearance(self) -> None:
        """Refresh density and background classes from the stored settings."""
        self.remove_class("comfortable", "compact")
        self.add_class(self.arch.settings.density)
        for mode in TRANSPARENCIES:
            self.remove_class(f"transparency-{mode}")
        self.add_class(f"transparency-{self.arch.settings.transparency}")

    def hints(self, key: str) -> Static:
        """Localized key binding hint shown at the bottom of a screen."""
        return Static(self.tr(key), id="key-hints")

    def on_locale_changed(self, message: LocaleChanged) -> None:
        # Remember the control the learner was using: recomposing throws it
        # away, and dropping the focus onto a scroll pane looks like a freeze.
        self._locale_focus = self.focused.id if self.focused is not None else None
        if self.arch.screen is self:
            self.refresh(recompose=True)
            self.call_after_refresh(self.ensure_focus, self._locale_focus)
        else:
            self._locale_dirty = True

    def on_screen_resume(self) -> None:
        self.apply_appearance()
        if self._locale_dirty:
            self._locale_dirty = False
            self.refresh(recompose=True)
            self.call_after_refresh(self.ensure_focus, self._locale_focus)

    def ensure_focus(self, widget_id: str | None = None) -> None:
        """Give the keyboard a starting point after widgets were rebuilt."""
        if widget_id:
            try:
                self.query_one(f"#{widget_id}").focus()
                return
            except NoMatches:
                pass
        if self.focused is None:
            self.focus_next()

    def action_scroll_content(self, direction: int) -> None:
        """Scroll the main content pane even when a button or list has focus."""
        if self.CONTENT_SCROLL is None:
            return
        try:
            pane = self.query_one(self.CONTENT_SCROLL)
        except NoMatches:
            return
        if direction < 0:
            pane.scroll_page_up(animate=False)
        else:
            pane.scroll_page_down(animate=False)

    def on_descendant_focus(self, event: DescendantFocus) -> None:
        """Keep the focused widget on screen inside cramped rows.

        A button row that is wider than the terminal does not scroll on its own,
        so tabbing to the last button would leave it invisible.
        """
        event.widget.scroll_visible(animate=False, force=True)

    def action_back(self) -> None:
        if len(self.arch.screen_stack) > 1:
            self.arch.pop_screen()
