"""Runtime translator with English fallback and missing-key logging."""

from __future__ import annotations

import string
from dataclasses import dataclass, field
from pathlib import Path

from ..config import FALLBACK_LOCALE, LOCALES, ensure_dir, user_state_dir
from .loader import BundleError, load_all


class TranslationError(RuntimeError):
    """Raised when the active locale is not supported."""


class _SafeDict(dict):
    """``str.format_map`` helper that leaves unknown placeholders intact."""

    def __missing__(self, key: str) -> str:  # pragma: no cover - trivial
        return "{" + key + "}"


@dataclass
class Translator:
    """Translates dotted keys for the active locale."""

    data_dir: Path
    locale: str = FALLBACK_LOCALE
    _cache: dict[str, dict[str, str]] = field(default_factory=dict, init=False)
    _missing: list[str] = field(default_factory=list, init=False)
    _logged: set[str] = field(default_factory=set, init=False)

    def __post_init__(self) -> None:
        if self.locale not in LOCALES:
            self.locale = FALLBACK_LOCALE

    # ------------------------------------------------------------------ locale
    def set_locale(self, locale: str) -> None:
        if locale not in LOCALES:
            raise TranslationError(f"unsupported locale: {locale!r}")
        self.locale = locale

    @property
    def locales(self) -> tuple[str, ...]:
        return LOCALES

    # ------------------------------------------------------------------- lookup
    def _bundle(self, locale: str) -> dict[str, str]:
        if locale not in self._cache:
            try:
                self._cache[locale] = load_all(self.data_dir, locale)
            except BundleError:
                self._cache[locale] = {}
        return self._cache[locale]

    def has(self, key: str) -> bool:
        return key in self._bundle(self.locale) or key in self._bundle(FALLBACK_LOCALE)

    def t(self, key: str, /, **params: object) -> str:
        """Translate ``key``; unknown keys fall back to English, then to a marker."""
        template = self._bundle(self.locale).get(key)
        if template is None:
            template = self._bundle(FALLBACK_LOCALE).get(key)
        if template is None:
            self._note_missing(key)
            return f"⟨{key}⟩"
        if not params:
            return template
        try:
            return string.Formatter().vformat(template, (), _SafeDict(params))
        except (KeyError, IndexError, ValueError):  # pragma: no cover - defensive
            return template

    # -------------------------------------------------------------- diagnostics
    @property
    def missing_keys(self) -> tuple[str, ...]:
        return tuple(sorted(set(self._missing)))

    def _note_missing(self, key: str) -> None:
        if key not in self._logged:
            self._logged.add(key)
            self._missing.append(key)

    def flush_missing_log(self) -> Path | None:
        """Write unresolved keys to the state directory (best effort)."""
        if not self._missing:
            return None
        try:
            directory = ensure_dir(user_state_dir())
            path = directory / "missing_i18n.log"
            with path.open("a", encoding="utf-8") as handle:
                for key in sorted(set(self._missing)):
                    handle.write(f"{self.locale}\t{key}\n")
            return path
        except OSError:  # pragma: no cover - read-only home
            return None
