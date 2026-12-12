"""Dangerous command detection.

Patterns live in ``data/safety/dangerous_patterns.yaml`` so that explanations are
translatable and reviewable. A built-in set is used when the data directory is
unavailable. Matching happens *before* execution; a ``critical`` finding blocks
the command entirely, a ``warning`` lets it run and is reported to the UI.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..i18n.localized import LocalizedText

SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}


@dataclass(frozen=True)
class SafetyPattern:
    """One dangerous pattern with a bilingual explanation."""

    id: str
    pattern: str
    severity: str = "warning"
    title: LocalizedText | None = None
    why: LocalizedText | None = None
    safer: LocalizedText | None = None
    regex: re.Pattern[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        try:
            compiled = re.compile(self.pattern, re.IGNORECASE)
        except re.error:  # pragma: no cover - invalid data
            compiled = re.compile(r"(?!)")
        object.__setattr__(self, "regex", compiled)

    def matches(self, line: str) -> bool:
        return bool(self.regex.search(line))


#: Minimal built-in guard, used if the YAML file is missing.
_BUILTIN: tuple[dict[str, Any], ...] = (
    {
        "id": "rm_root",
        "pattern": r"\brm\s+(-[a-zA-Z]*\s+)*(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r)[a-zA-Z]*\s+(-[a-zA-Z-]+\s+)*(/|/\*)\s*$",
        "severity": "critical",
    },
    {"id": "mkfs", "pattern": r"\bmkfs(\.\w+)?\s+.*\b/dev/", "severity": "critical"},
    {"id": "dd_device", "pattern": r"\bdd\b.*\bof=/dev/", "severity": "critical"},
    {"id": "redirect_device", "pattern": r">\s*/dev/(sd|nvme|hd|vd)", "severity": "critical"},
    {"id": "chmod_root", "pattern": r"\bchmod\s+(-[a-zA-Z]+\s+)*0?777\s+(-[a-zA-Z]+\s+)*/\s*$", "severity": "critical"},
    {"id": "fork_bomb", "pattern": r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "severity": "critical"},
    {"id": "curl_pipe_sh", "pattern": r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba)?sh\b", "severity": "critical"},
    {"id": "pacman_rdd", "pattern": r"\bpacman\b.*\s-Rdd\b", "severity": "warning"},
    {"id": "rm_rf_home", "pattern": r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(~|/home/\w+)\s*$", "severity": "warning"},
    {"id": "chmod_777", "pattern": r"\bchmod\s+(-R\s+)?0?777\b", "severity": "warning"},
)


@dataclass
class SafetyScanner:
    """Searches a command line for dangerous patterns."""

    patterns: tuple[SafetyPattern, ...] = ()

    def scan(self, line: str) -> list[SafetyPattern]:
        """All patterns matching ``line``, most severe first."""
        stripped = line.strip()
        if not stripped:
            return []
        hits = [pattern for pattern in self.patterns if pattern.matches(stripped)]
        return sorted(hits, key=lambda item: SEVERITY_ORDER.get(item.severity, 0), reverse=True)

    def worst(self, line: str) -> SafetyPattern | None:
        hits = self.scan(line)
        return hits[0] if hits else None

    @classmethod
    def from_data(cls, data_dir: Path) -> SafetyScanner:
        """Load patterns from ``data/safety/dangerous_patterns.yaml``."""
        path = data_dir / "safety" / "dangerous_patterns.yaml"
        raw: Any = None
        if path.is_file():
            try:
                raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError):
                raw = None
        if not isinstance(raw, list):
            raw = list(_BUILTIN)
        patterns: list[SafetyPattern] = []
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping) or "pattern" not in item:
                continue
            patterns.append(_parse_pattern(item, index))
        if not patterns:  # pragma: no cover - defensive
            patterns = [_parse_pattern(item, i) for i, item in enumerate(_BUILTIN)]
        return cls(tuple(patterns))


def _parse_pattern(raw: Mapping[str, Any], index: int) -> SafetyPattern:
    def text(key: str) -> LocalizedText | None:
        value = raw.get(key)
        if isinstance(value, Mapping):
            try:
                return LocalizedText.parse(value, where=f"safety[{index}].{key}")
            except ValueError:
                return None
        return None

    return SafetyPattern(
        id=str(raw.get("id", f"pattern_{index}")),
        pattern=str(raw["pattern"]),
        severity=str(raw.get("severity", "warning")),
        title=text("title"),
        why=text("why"),
        safer=text("safer"),
    )
