"""Value objects for localized content.

Lesson and command files carry every human-readable string twice, keyed by
locale. These wrappers hide the fallback logic so that UI code only ever asks
for "the text in the current language".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..config import FALLBACK_LOCALE


class LocalizationError(ValueError):
    """Raised when a localized field is malformed."""


@dataclass(frozen=True)
class LocalizedText:
    """A single string available in one or more locales."""

    values: Mapping[str, str]

    @classmethod
    def parse(cls, raw: Any, *, where: str = "") -> LocalizedText:
        """Build from YAML data (``{en: ..., de: ...}`` or a plain string)."""
        suffix = f" ({where})" if where else ""
        if isinstance(raw, str):
            return cls({FALLBACK_LOCALE: raw})
        if not isinstance(raw, Mapping):
            raise LocalizationError(f"expected a localized mapping{suffix}, got {type(raw).__name__}")
        values: dict[str, str] = {}
        for locale, value in raw.items():
            if not isinstance(locale, str) or not isinstance(value, str):
                raise LocalizationError(f"localized mapping must map locale -> str{suffix}")
            if value.strip():
                values[locale] = value
        if FALLBACK_LOCALE not in values:
            raise LocalizationError(f"missing '{FALLBACK_LOCALE}' text{suffix}")
        return cls(values)

    def get(self, locale: str, fallback: str = FALLBACK_LOCALE) -> str:
        """Text in ``locale``, falling back to English."""
        value = self.values.get(locale)
        if value:
            return value
        return self.values.get(fallback, "")

    @property
    def locales(self) -> tuple[str, ...]:
        return tuple(self.values)

    def __bool__(self) -> bool:  # pragma: no cover - convenience only
        return bool(self.values)


@dataclass(frozen=True)
class LocalizedList:
    """A list of strings available in one or more locales."""

    values: Mapping[str, tuple[str, ...]]

    @classmethod
    def parse(cls, raw: Any, *, where: str = "") -> LocalizedList:
        suffix = f" ({where})" if where else ""
        if not isinstance(raw, Mapping):
            raise LocalizationError(f"expected a localized list mapping{suffix}")
        values: dict[str, tuple[str, ...]] = {}
        for locale, items in raw.items():
            if isinstance(items, str):
                items = [items]
            if not isinstance(items, Sequence) or isinstance(items, (bytes, bytearray)):
                raise LocalizationError(f"locale '{locale}' must be a list{suffix}")
            cleaned = tuple(str(item) for item in items if str(item).strip())
            if cleaned:
                values[locale] = cleaned
        if FALLBACK_LOCALE not in values:
            raise LocalizationError(f"missing '{FALLBACK_LOCALE}' list{suffix}")
        return cls(values)

    def get(self, locale: str, fallback: str = FALLBACK_LOCALE) -> tuple[str, ...]:
        value = self.values.get(locale)
        if value:
            return value
        return self.values.get(fallback, ())

    @property
    def locales(self) -> tuple[str, ...]:
        return tuple(self.values)
