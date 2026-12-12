"""Text helpers: sizes, truncation, markup safety."""

from __future__ import annotations

import re

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


def human_size(num_bytes: int) -> str:
    """Format a byte count the way ``ls -h`` / ``du -h`` would."""
    value = float(num_bytes)
    if value < 1024:
        return str(int(value))
    for unit in ("K", "M", "G", "T", "P"):
        value /= 1024
        if value < 1024:
            return f"{value:.1f}{unit}" if value < 10 else f"{value:.0f}{unit}"
    return f"{value:.0f}P"


def shorten(text: str, width: int, ellipsis: str = "…") -> str:
    """Truncate ``text`` to ``width`` characters, appending an ellipsis."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return ellipsis
    return text[: width - 1] + ellipsis


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from captured command output."""
    return _ANSI_RE.sub("", text)
