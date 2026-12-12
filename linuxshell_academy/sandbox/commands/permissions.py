"""Permissions: ``chmod`` (octal and symbolic), ``chown``, ``umask``."""

from __future__ import annotations

import re

from ..vfs import VFSError, VFSPermissionDenied
from .registry import CommandContext, CommandResult, command, flag, split_options

_SYMBOLIC = re.compile(r"^([ugoa]*)([+\-=])([rwx]+)$")
_WHO_SHIFT = {"u": 6, "g": 3, "o": 0}


def _apply_symbolic(mode: int, who: str, operator: str, permissions: str) -> int:
    targets = [6, 3, 0] if who in {"", "a"} else [_WHO_SHIFT[char] for char in who]
    add = 0
    for permission in permissions:
        add |= {"r": 4, "w": 2, "x": 1}[permission]
    result = mode
    for shift in targets:
        bits = add << shift
        if operator == "+":
            result |= bits
        elif operator == "-":
            result &= ~bits
        else:
            mask = 0o7 << shift
            result = (result & ~mask) | bits
    return result


def _parse_mode(current: int, spec: str) -> int | None:
    if re.fullmatch(r"[0-7]{3,4}", spec):
        return int(spec, 8)
    match = _SYMBOLIC.fullmatch(spec)
    if not match:
        return None
    who, operator, permissions = match.groups()
    return _apply_symbolic(current, who, operator, permissions)


def _collect(ctx: CommandContext, operands: list[str], recursive: bool) -> list[tuple[str, str]]:
    session = ctx.session
    pairs: list[tuple[str, str]] = []
    for operand in operands:
        base = session.vfs.normalize(operand, session.cwd)
        try:
            real = session.vfs.resolve(base)
        except VFSError:
            continue
        if recursive and session.vfs.is_dir(real):
            for path, _node in session.vfs.walk(real):
                pairs.append((path, operand))
        else:
            pairs.append((real, operand))
    return pairs


@command("chmod")
def cmd_chmod(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    if len(operands) < 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="chmod")
    spec, *targets = operands
    errors: list[str] = []
    changed = 0
    for path, original in _collect(ctx, targets, recursive=flag(flags, "R")):
        try:
            node = session.vfs.get(path)
            new_mode = _parse_mode(node.mode, spec)
            if new_mode is None:
                return ctx.fail("sandbox.errors.invalid_mode", cmd="chmod", mode=spec)
            session.vfs.chmod(path, new_mode)
            changed += 1
        except VFSPermissionDenied:
            errors.append(ctx.msg("sandbox.errors.operation_not_permitted", cmd="chmod", path=original))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="chmod", path=original))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


@command("chown")
def cmd_chown(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    if len(operands) < 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="chown")
    owner_spec, *targets = operands
    user, _, group = owner_spec.partition(":")
    from ..fixtures import OWNERS

    if user and user not in OWNERS and not user.isdigit():
        return ctx.fail("sandbox.errors.invalid_user", cmd="chown", user=user)
    uid = int(user) if user.isdigit() else OWNERS.get(user, 1000)
    gid = uid
    if group:
        if group not in OWNERS and not group.isdigit():
            return ctx.fail("sandbox.errors.invalid_user", cmd="chown", user=group)
        gid = int(group) if group.isdigit() else OWNERS.get(group, 1000)

    errors: list[str] = []
    for path, original in _collect(ctx, targets, recursive=flag(flags, "R")):
        try:
            session.vfs.chown(path, uid, gid)
        except VFSPermissionDenied:
            errors.append(ctx.msg("sandbox.errors.operation_not_permitted", cmd="chown", path=original))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="chown", path=original))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


@command("umask")
def cmd_umask(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return CommandResult(stdout=f"{session.umask_value:04o}")
    spec = ctx.args[0]
    if not re.fullmatch(r"[0-7]{3,4}", spec):
        return ctx.fail("sandbox.errors.invalid_mode", cmd="umask", mode=spec)
    session.umask_value = int(spec, 8)
    return CommandResult()
