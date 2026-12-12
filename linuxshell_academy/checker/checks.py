"""Check implementations.

Every check reads the sandbox state (VFS, history, simulated package database)
and returns whether the task goal is met plus a reason key for localized
feedback. No check compares typed text against a solution string.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from ..sandbox.vfs import VFS, VFSError

CheckFunction = Callable[["CheckContext"], tuple[bool, str, dict[str, Any]]]


class CheckContext:
    """Everything a check may inspect."""

    def __init__(self, session, params: Mapping[str, Any]) -> None:
        self.session = session
        self.params = params
        self.vfs: VFS = session.vfs

    # helpers ---------------------------------------------------------------
    def text(self, key: str, default: str = "") -> str:
        value = self.params.get(key, default)
        return str(value) if value is not None else default

    def flag(self, key: str, default: bool = False) -> bool:
        value = self.params.get(key, default)
        return bool(value)

    def path(self) -> str:
        return self.vfs.normalize(self.text("path"), self.session.cwd)

    def relative(self) -> str:
        raw = self.text("path")
        return raw

    def mode(self) -> int | None:
        raw = self.params.get("mode")
        if raw is None:
            return None
        try:
            return int(str(raw), 8)
        except ValueError:
            return None


def _result(ok: bool, reason: str = "ok", **params: Any) -> tuple[bool, str, dict[str, Any]]:
    return ok, reason, params


# --------------------------------------------------------------------- checks
def check_command_executed(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    expected = ctx.params.get("argv") or []
    if isinstance(expected, str):
        expected = expected.split()
    expected = [str(item) for item in expected]
    match = ctx.text("match", "exact")
    ignore_exit = ctx.flag("ignore_exit_code", False)
    for record in reversed(ctx.session.history):
        if not ignore_exit and record.exit_code != 0:
            continue
        actual = list(record.argv)
        if match == "contains":
            if all(item in actual for item in expected):
                return _result(True)
        elif actual == expected:
            return _result(True)
    return _result(False, "not_found", expected=" ".join(expected))


def check_commands_in_order(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    sequence = ctx.params.get("sequence") or []
    if not isinstance(sequence, list):
        return _result(False, "invalid_config")
    wanted = [[str(item) for item in (entry if isinstance(entry, list) else str(entry).split())] for entry in sequence]
    position = 0
    for record in ctx.session.history:
        if record.exit_code != 0:
            continue
        if position < len(wanted) and record.argv == wanted[position]:
            position += 1
    return _result(position == len(wanted), "incomplete", done=position, total=len(wanted))


def check_current_directory(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    expected = ctx.vfs.normalize(ctx.text("path"), "/")
    actual = ctx.session.cwd
    try:
        actual = ctx.vfs.resolve(actual)
        expected = ctx.vfs.resolve(expected) if ctx.vfs.exists(expected) else expected
    except VFSError:
        pass
    return _result(actual == expected, "mismatch", expected=ctx.text("path"), found=actual)


def check_path_exists(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    kind = ctx.text("kind", "")
    try:
        path = ctx.path()
        # A symlink check must look at the link itself, not at its target.
        node = ctx.vfs.get(path if kind == "symlink" else ctx.vfs.resolve(path))
    except VFSError:
        return _result(False, "missing", path=ctx.relative())
    if kind and node.kind != kind:
        return _result(False, "wrong_kind", path=ctx.relative(), expected=kind, found=node.kind)
    return _result(True)


def check_path_absent(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    try:
        ctx.vfs.get(ctx.path())
    except VFSError:
        return _result(True)
    return _result(False, "still_exists", path=ctx.relative())


def check_permissions(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    expected = ctx.mode()
    if expected is None:
        return _result(False, "invalid_config")
    try:
        node = ctx.vfs.get(ctx.vfs.resolve(ctx.path()))
    except VFSError:
        return _result(False, "missing", path=ctx.relative())
    actual = node.mode & 0o777
    if actual != expected:
        return _result(
            False,
            "mode_mismatch",
            path=ctx.relative(),
            expected=f"{expected:04o}",
            found=f"{actual:04o}",
        )
    owner = ctx.params.get("owner")
    if owner is not None:
        expected_uid = {"root": 0, "learner": 1000}.get(str(owner), None)
        if expected_uid is not None and node.uid != expected_uid:
            return _result(False, "owner_mismatch", path=ctx.relative(), expected=str(owner), found=ctx.session.user_name(node.uid))
    group = ctx.params.get("group")
    if group is not None:
        expected_gid = {"root": 0, "learner": 1000}.get(str(group), None)
        if expected_gid is not None and node.gid != expected_gid:
            return _result(False, "group_mismatch", path=ctx.relative(), expected=str(group), found=ctx.session.group_name(node.gid))
    return _result(True)


def check_file_contents(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    try:
        content = ctx.vfs.read(ctx.path())
    except VFSError:
        return _result(False, "missing", path=ctx.relative())
    if "equals" in ctx.params:
        expected = str(ctx.params["equals"])
        return _result(content == expected, "content_mismatch", path=ctx.relative())
    if "contains" in ctx.params:
        needle = str(ctx.params["contains"])
        return _result(needle in content, "content_missing", path=ctx.relative(), expected=needle)
    if "regex" in ctx.params:
        try:
            pattern = re.compile(str(ctx.params["regex"]))
        except re.error:
            return _result(False, "invalid_config")
        return _result(bool(pattern.search(content)), "content_missing", path=ctx.relative(), expected=str(ctx.params["regex"]))
    return _result(False, "invalid_config")


def check_listing_equals(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    expected = {str(item) for item in ctx.params.get("entries", [])}
    hidden = ctx.text("hidden", "include")
    try:
        entries = set(ctx.vfs.listdir(ctx.vfs.resolve(ctx.path())))
    except VFSError:
        return _result(False, "missing", path=ctx.relative())
    if hidden == "ignore":
        entries = {entry for entry in entries if not entry.startswith(".")}
    missing = sorted(expected - entries)
    extra = sorted(entries - expected)
    return _result(
        not missing and not extra,
        "mismatch",
        path=ctx.relative(),
        missing=", ".join(missing) or "—",
        extra=", ".join(extra) or "—",
    )


def check_output_matches(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    pattern_text = ctx.text("pattern")
    if not pattern_text:
        return _result(False, "invalid_config")
    try:
        pattern = re.compile(pattern_text, re.MULTILINE)
    except re.error:
        return _result(False, "invalid_config")
    stream = ctx.text("stream", "both")
    scope = ctx.text("scope", "last")
    records = ctx.session.history
    if not records:
        return _result(False, "no_output", expected=pattern_text)
    selected = records[-1:] if scope == "last" else records
    for record in selected:
        text = ""
        if stream in {"both", "stdout"}:
            text += record.stdout
        if stream in {"both", "stderr"}:
            text += "\n" + record.stderr
        if pattern.search(text):
            return _result(True)
    return _result(False, "no_match", expected=pattern_text)


def check_exit_code(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    expected = int(ctx.params.get("value", 0))
    if not ctx.session.history:
        return _result(False, "no_output", expected=str(expected))
    actual = ctx.session.history[-1].exit_code
    return _result(actual == expected, "mismatch", expected=str(expected), found=str(actual))


SIM_STATE_AREAS = {"pacman": "pacman", "dnf": "packages", "apt": "packages", "packages": "packages"}


def check_sim_state(ctx: CheckContext) -> tuple[bool, str, dict[str, Any]]:
    area = ctx.text("area", "pacman")
    field = ctx.text("field", "installed")
    package = ctx.text("package")
    expected = ctx.params.get("value", True)
    store = SIM_STATE_AREAS.get(area)
    if store is None:
        return _result(False, "invalid_config")
    state = ctx.session.sim_state.get(store, {})
    installed = state.get("installed", {})
    if field == "installed":
        actual = package in installed
    elif field == "version":
        actual = installed.get(package)
    elif field == "reason":
        actual = state.get("reasons", {}).get(package)
    else:
        return _result(False, "invalid_config")
    return _result(actual == expected, "mismatch", package=package, expected=str(expected), found=str(actual))


CHECK_TYPES: dict[str, CheckFunction] = {
    "command_executed": check_command_executed,
    "commands_in_order": check_commands_in_order,
    "current_directory_is": check_current_directory,
    "path_exists": check_path_exists,
    "path_absent": check_path_absent,
    "permissions_are": check_permissions,
    "file_contents": check_file_contents,
    "listing_equals": check_listing_equals,
    "output_matches": check_output_matches,
    "exit_code_is": check_exit_code,
    "sim_state": check_sim_state,
}

#: Check types that require a ``path`` parameter.
PATH_CHECKS = frozenset(
    {"path_exists", "path_absent", "permissions_are", "file_contents", "listing_equals", "current_directory_is"}
)
