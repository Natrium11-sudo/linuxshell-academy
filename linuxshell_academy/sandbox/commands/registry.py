"""Command registry for the practice shell."""

from __future__ import annotations

import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ... import config

if TYPE_CHECKING:
    from ..session import SandboxSession


@dataclass
class CommandResult:
    """What a command produced."""

    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    clear_screen: bool = False


@dataclass
class CommandContext:
    """Everything a command implementation may touch."""

    session: SandboxSession  # quoted to avoid a circular import at runtime
    argv: list[str]
    stdin: str = ""

    @property
    def name(self) -> str:
        return self.argv[0] if self.argv else ""

    @property
    def args(self) -> list[str]:
        return self.argv[1:]

    def msg(self, key: str, /, **params: object) -> str:
        return self.session.msg(key, **params)

    def out(self, text: str) -> CommandResult:
        return CommandResult(stdout=text)

    def fail(self, key: str, **params: object) -> CommandResult:
        return CommandResult(stderr=self.msg(key, **params), exit_code=1)


Handler = Callable[[CommandContext], CommandResult]

_REGISTRY: dict[str, Handler] = {}


def command(*names: str) -> Callable[[Handler], Handler]:
    """Register a handler for one or more command names."""

    def decorator(handler: Handler) -> Handler:
        for name in names:
            _REGISTRY[name] = handler
        return handler

    return decorator


def get(name: str) -> Handler | None:
    return _REGISTRY.get(name)


def names() -> list[str]:
    return sorted(_REGISTRY)


def known(name: str) -> bool:
    return name in _REGISTRY


# --------------------------------------------------------------------- helpers
def split_options(args: Iterable[str], *, with_value: str = "") -> tuple[list[str], dict[str, str | bool], list[str]]:
    """Split ``argv`` into grouped short flags and operands.

    ``-la`` becomes ``["l", "a"]``. Long flags are kept as-is. ``with_value``
    lists short flags that consume the next argument (e.g. ``"nd"``).
    """
    flags: dict[str, str | bool] = {}
    operands: list[str] = []
    items = list(args)
    index = 0
    while index < len(items):
        item = items[index]
        if item == "--":
            operands.extend(items[index + 1 :])
            break
        if item.startswith("--") and len(item) > 2:
            key, _, value = item[2:].partition("=")
            if value:
                flags[key] = value
            elif key in with_value and index + 1 < len(items):
                index += 1
                flags[key] = items[index]
            else:
                flags[key] = True
        elif item.startswith("-") and item != "-" and len(item) > 1:
            chars = item[1:]
            pos = 0
            while pos < len(chars):
                char = chars[pos]
                if char in with_value and pos == len(chars) - 1 and index + 1 < len(items):
                    index += 1
                    flags[char] = items[index]
                elif char in with_value and pos < len(chars) - 1:
                    flags[char] = chars[pos + 1 :]
                    break
                else:
                    flags[char] = True
                pos += 1
        else:
            operands.append(item)
        index += 1
    return list(flags), flags, operands


def flag(flags: dict[str, str | bool], *names: str) -> bool:
    return any(name in flags for name in names)


def flag_value(flags: dict[str, str | bool], *names: str, default: str = "") -> str:
    for name in names:
        value = flags.get(name)
        if isinstance(value, str):
            return value
    return default


def read_lines(path: str, content: str) -> list[str]:
    """Split file content into lines, keeping a trailing newline semantic."""
    if not content:
        return []
    lines = content.splitlines()
    return lines


def format_error(ctx: CommandContext, exc: Exception) -> CommandResult:
    """Map a VFS exception to a command error message."""
    key = "sandbox.errors.generic"
    path = getattr(exc, "args", [""])[0] if getattr(exc, "args", None) else ""
    name = type(exc).__name__
    mapping = {
        "VFSNotFound": "sandbox.errors.no_such_file",
        "VFSNotADirectory": "sandbox.errors.not_a_directory",
        "VFSIsADirectory": "sandbox.errors.is_a_directory",
        "VFSPermissionDenied": "sandbox.errors.permission_denied",
        "VFSReadOnly": "sandbox.errors.read_only",
        "VFSExists": "sandbox.errors.exists",
        "VFSNotEmpty": "sandbox.errors.not_empty",
        "VFSLoop": "sandbox.errors.no_such_file",
    }
    key = mapping.get(name, key)
    return CommandResult(stderr=ctx.msg(key, cmd=ctx.name, path=path), exit_code=1)


def internal_error(ctx: CommandContext, exc: Exception) -> CommandResult:
    """Last-resort handler: report, log, never crash the TUI."""
    try:
        log_dir = config.ensure_dir(config.user_state_dir())
        with (log_dir / "sandbox_errors.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{ctx.name} {ctx.argv}: {exc}\n")
            traceback.print_exc(file=handle)
    except OSError:  # pragma: no cover
        pass
    return CommandResult(stderr=f"{ctx.name}: internal simulation error ({type(exc).__name__})", exit_code=2)
