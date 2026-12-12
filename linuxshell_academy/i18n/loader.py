"""Loading translation bundles from ``data/translations/<locale>/*.yaml``."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml


class BundleError(ValueError):
    """Raised when a translation file cannot be read."""


def flatten(data: Any, prefix: str = "") -> Iterator[tuple[str, str]]:
    """Flatten nested YAML into dotted keys with string values."""
    if isinstance(data, dict):
        for key, value in data.items():
            if not isinstance(key, str):
                raise BundleError(f"translation keys must be strings, got {key!r}")
            child = f"{prefix}.{key}" if prefix else key
            yield from flatten(value, child)
    elif isinstance(data, list):
        raise BundleError(f"translation value for '{prefix}' must not be a list")
    elif data is None:
        return
    else:
        yield prefix, str(data)


def load_bundle(directory: Path) -> dict[str, str]:
    """Load and flatten every ``*.yaml`` file in ``directory``."""
    if not directory.is_dir():
        raise BundleError(f"translation directory missing: {directory}")
    strings: dict[str, str] = {}
    for path in sorted(directory.glob("*.yaml")):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:  # pragma: no cover - defensive
            raise BundleError(f"{path.name}: invalid YAML: {exc}") from exc
        if not isinstance(raw, dict):
            raise BundleError(f"{path.name}: top level must be a mapping")
        for key, value in flatten(raw):
            if key in strings:
                raise BundleError(f"duplicate translation key '{key}' in {path.name}")
            strings[key] = value
    return strings


def load_all(root: Path, locale: str) -> dict[str, str]:
    """Load the bundle of one locale below ``root/translations``."""
    return load_bundle(root / "translations" / locale)


def missing_keys(reference: dict[str, str], other: dict[str, str]) -> list[str]:
    """Keys present in ``reference`` but absent in ``other``."""
    return sorted(set(reference) - set(other))
