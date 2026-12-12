"""Application-wide constants and path resolution.

LinuxShell Academy keeps all user data inside XDG directories. Content (lessons,
translations, command reference, fixtures) ships read-only next to the package.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "LinuxShell Academy"
APP_SLUG = "linuxshell-academy"

#: Locales supported by the interface and the content. English is the fallback.
LOCALES: tuple[str, ...] = ("en", "de")
FALLBACK_LOCALE = "en"

LOCALE_LABELS = {"en": "English", "de": "Deutsch"}

DIFFICULTIES: tuple[str, ...] = ("all", "beginner", "intermediate", "advanced")
DIFFICULTY_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}

#: Distributions a lesson can be written for. Lessons without ``systems`` fit
#: all of them; only the package management lessons differ.
SYSTEMS: tuple[str, ...] = ("arch", "fedora", "ubuntu")
SYSTEM_LABELS = {"arch": "Arch Linux", "fedora": "Fedora", "ubuntu": "Ubuntu"}

DENSITIES: tuple[str, ...] = ("comfortable", "compact")
GLYPH_STYLES: tuple[str, ...] = ("unicode", "ascii")

#: Background modes. ``full`` lets the terminal's own (possibly transparent)
#: background show through, ``panels`` tints only panels, ``solid`` is opaque.
TRANSPARENCIES: tuple[str, ...] = ("solid", "panels", "full")

#: Built-in Textual themes offered in the settings. Unknown names are skipped.
THEMES: tuple[str, ...] = (
    "textual-dark",
    "textual-light",
    "nord",
    "gruvbox",
    "dracula",
    "catppuccin-mocha",
    "catppuccin-latte",
    "tokyo-night",
    "rose-pine",
    "rose-pine-moon",
    "rose-pine-dawn",
    "solarized-dark",
    "solarized-light",
    "monokai",
    "atom-one-dark",
    "atom-one-light",
    "flexoki",
    "textual-ansi",
)

DEFAULT_SETTINGS = {
    "locale": FALLBACK_LOCALE,
    "system": "arch",
    "difficulty": "all",
    "theme": "textual-dark",
    "transparency": "solid",
    "density": "comfortable",
    "glyphs": "unicode",
    "use_real_man": "true",
    # Optional AI assistant (off by default). It is the only feature that can
    # send a request over the network; the key is stored in the local database.
    "ai_enabled": "false",
    "ai_base_url": "https://api.openai.com/v1",
    "ai_model": "",
    "ai_api_key": "",
}


def no_color_requested() -> bool:
    """True when ``NO_COLOR`` is set (https://no-color.org).

    The app then starts with the monochrome theme instead of the stored one.
    The stored preference is not overwritten, so removing the variable restores
    the previous appearance.
    """
    return bool(os.environ.get("NO_COLOR"))


def xdg_data_home() -> Path:
    """Return ``$XDG_DATA_HOME`` or ``~/.local/share``."""
    raw = os.environ.get("XDG_DATA_HOME")
    base = Path(raw) if raw else Path.home() / ".local" / "share"
    return base


def xdg_state_home() -> Path:
    """Return ``$XDG_STATE_HOME`` or ``~/.local/state``."""
    raw = os.environ.get("XDG_STATE_HOME")
    base = Path(raw) if raw else Path.home() / ".local" / "state"
    return base


def user_data_dir() -> Path:
    """Directory for progress, settings and snapshots."""
    return xdg_data_home() / APP_SLUG


def user_state_dir() -> Path:
    """Directory for logs."""
    return xdg_state_home() / APP_SLUG


def database_path() -> Path:
    return user_data_dir() / "state.db"


def snapshots_dir() -> Path:
    return user_data_dir() / "sandboxes"


def user_lessons_dir() -> Path:
    """Lessons written by the optional AI assistant."""
    return user_data_dir() / "lessons"


def _candidate_data_dirs() -> list[Path]:
    here = Path(__file__).resolve().parent
    candidates: list[Path] = []
    env = os.environ.get("LINUXSHELL_DATA")
    if env:
        candidates.append(Path(env))
    candidates += [
        here / "data",  # installed wheel (force-included data)
        here.parent / "data",  # source checkout
        Path.cwd() / "data",
        Path("/usr/share") / APP_SLUG / "data",
        Path(sys.prefix) / "share" / APP_SLUG / "data",
    ]
    return candidates


def data_dir() -> Path:
    """Locate the read-only content directory.

    Raises:
        FileNotFoundError: if no candidate contains ``lessons`` and
            ``translations``.
    """
    for candidate in _candidate_data_dirs():
        if (candidate / "translations").is_dir() and (candidate / "lessons").is_dir():
            return candidate
    searched = "\n".join(f"  - {p}" for p in _candidate_data_dirs())
    raise FileNotFoundError(
        "Content directory not found. Set LINUXSHELL_DATA or pass --data-dir.\n"
        f"Searched:\n{searched}"
    )


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path
