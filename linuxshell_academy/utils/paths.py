"""Path helpers used by the sandbox and the UI."""

from __future__ import annotations

import posixpath
from pathlib import Path


def normalize_virtual_path(path: str, cwd: str = "/") -> str:
    """Turn ``path`` into a normalized absolute POSIX path inside the sandbox.

    ``~`` and ``~user`` are *not* expanded here; the shell layer does that so it
    can use the sandbox' own ``$HOME``.
    """
    if not path:
        return cwd
    if not path.startswith("/"):
        path = posixpath.join(cwd, path)
    normalized = posixpath.normpath(path)
    return "/" if normalized in (".", "") else normalized


def is_within(path: str, root: str) -> bool:
    """Return True if ``path`` equals ``root`` or lies below it."""
    if root == "/":
        return path.startswith("/")
    return path == root or path.startswith(root.rstrip("/") + "/")


def relative_to(path: str, root: str) -> str:
    """Return ``path`` relative to ``root`` (``.`` when identical)."""
    rel = posixpath.relpath(path, root)
    return rel


def display_path(path: str, home: str) -> str:
    """Shorten a virtual path for prompts: ``/home/learner/x`` -> ``~/x``."""
    if path == home:
        return "~"
    if home != "/" and path.startswith(home + "/"):
        return "~" + path[len(home):]
    return path


def real_directory_hint() -> str:
    """Human readable hint used in error messages."""
    return str(Path.home())
