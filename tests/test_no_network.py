"""The application must run fully offline.

This test parses the package sources (never imports the app) and fails if any
module that can open a network connection is imported. The only exception is the
opt-in AI assistant, which lives in ``ai/client.py`` and is never called while
the assistant is switched off.
"""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "linuxshell_academy"
NETWORK_MODULES = {
    "socket",
    "ssl",
    "urllib",
    "urllib3",
    "http",
    "httplib",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
    "telnetlib",
    "xmlrpc",
    "webbrowser",
}


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


ALLOWED_NETWORK = {Path("ai/client.py")}


def test_no_network_imports() -> None:
    offenders = {}
    for path in PACKAGE.rglob("*.py"):
        bad = imported_modules(path) & NETWORK_MODULES
        if bad and path.relative_to(PACKAGE) not in ALLOWED_NETWORK:
            offenders[str(path.relative_to(PACKAGE))] = sorted(bad)
    assert not offenders, f"network-capable imports found: {offenders}"


def test_only_the_ai_client_opens_connections() -> None:
    """Network code exists in exactly one, opt-in module."""
    users = [
        path.relative_to(PACKAGE)
        for path in PACKAGE.rglob("*.py")
        if imported_modules(path) & NETWORK_MODULES
    ]
    assert users == [Path("ai/client.py")]


def test_subprocess_only_used_for_readonly_man() -> None:
    """``subprocess`` is allowed only to call the system's read-only man viewer."""
    for path in PACKAGE.rglob("*.py"):
        if "subprocess" not in imported_modules(path):
            continue
        assert path.name == "tooling.py", f"unexpected subprocess use in {path}"
        source = path.read_text(encoding="utf-8")
        assert "man" in source
        # No shell=True, no user-provided command execution.
        assert "shell=True" not in source
        assert "os.system" not in source


def test_content_has_no_tracking_or_api_endpoints() -> None:
    data = PACKAGE.parent / "data"
    suspicious = ("google-analytics", "segment.io", "sentry.io", "mixpanel", "/api/v1")
    for path in data.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8").lower()
        for needle in suspicious:
            assert needle not in text, f"{path} contains {needle}"
