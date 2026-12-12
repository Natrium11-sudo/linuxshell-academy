"""Messages exchanged between the app and its screens."""

from __future__ import annotations

from textual.message import Message


class LocaleChanged(Message):
    """Posted to every screen when the user switches language."""

    def __init__(self, locale: str) -> None:
        super().__init__()
        self.locale = locale
