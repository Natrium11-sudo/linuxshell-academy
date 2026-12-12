"""User settings persisted in SQLite."""

from __future__ import annotations

from collections.abc import Iterable

from ..config import DEFAULT_SETTINGS, LOCALES, SYSTEMS, TRANSPARENCIES
from .db import Database

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class SettingsStore:
    """Key/value settings with typed accessors and validation on write."""

    def __init__(self, db: Database) -> None:
        self._db = db

    # ------------------------------------------------------------------ basics
    def get(self, key: str, default: str | None = None) -> str:
        row = self._db.connection.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        if row is not None:
            return str(row["value"])
        if default is not None:
            return default
        return str(DEFAULT_SETTINGS.get(key, ""))

    def is_set(self, key: str) -> bool:
        """True when the user (or a previous run) stored this key explicitly."""
        row = self._db.connection.execute(
            "SELECT 1 FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row is not None

    def get_bool(self, key: str, default: bool = True) -> bool:
        raw = self.get(key, "true" if default else "false").strip().lower()
        if raw in _TRUE:
            return True
        if raw in _FALSE:
            return False
        return default

    def set(self, key: str, value: str) -> None:
        if key not in DEFAULT_SETTINGS:
            raise KeyError(f"unknown setting: {key}")
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    def all(self) -> dict[str, str]:
        return {key: self.get(key) for key in DEFAULT_SETTINGS}

    # ---------------------------------------------------------------- specific
    @property
    def locale(self) -> str:
        value = self.get("locale")
        return value if value in LOCALES else "en"

    @locale.setter
    def locale(self, value: str) -> None:
        if value not in LOCALES:
            raise ValueError(f"unsupported locale: {value!r}")
        self.set("locale", value)

    def choice(self, key: str, allowed: Iterable[str]) -> str:
        value = self.get(key)
        options = tuple(allowed)
        return value if value in options else options[0]

    @property
    def theme(self) -> str:
        return self.get("theme")

    @property
    def transparency(self) -> str:
        return self.choice("transparency", TRANSPARENCIES)

    @property
    def density(self) -> str:
        return self.get("density")

    @property
    def glyphs(self) -> str:
        return self.get("glyphs")

    @property
    def difficulty(self) -> str:
        return self.get("difficulty")

    @property
    def system(self) -> str:
        """Distribution whose lessons are shown: arch, fedora or ubuntu."""
        return self.choice("system", SYSTEMS)

    @property
    def use_real_man(self) -> bool:
        return self.get_bool("use_real_man", default=True)

    @property
    def ai_enabled(self) -> bool:
        return self.get_bool("ai_enabled", default=False)

    @property
    def ai_base_url(self) -> str:
        return self.get("ai_base_url")

    @property
    def ai_model(self) -> str:
        return self.get("ai_model")

    @property
    def ai_api_key(self) -> str:
        return self.get("ai_api_key")
