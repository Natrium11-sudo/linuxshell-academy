"""Filesystem commands: navigation, creation, copying, removal, inspection."""

from __future__ import annotations

import posixpath
import time
from collections.abc import Iterable

from ...utils.text import human_size
from ..vfs import (
    VFSError,
    VFSExists,
    VFSIsADirectory,
    VFSNotFound,
)
from .registry import CommandContext, CommandResult, command, flag, split_options


def _mode_str(mode: int) -> str:
    return f"{mode:04o}"


def _long_line(session, name: str, path: str, node, human: bool) -> str:
    owner = session.user_name(node.uid)
    group = session.group_name(node.gid)
    links = 1
    size = node.size if node.kind == "file" else 4096
    size_text = human_size(size).rjust(6) if human else str(size).rjust(6)
    stamp = time.strftime("%b %d %H:%M", time.localtime(node.mtime))
    suffix = f" -> {node.target}" if node.kind == "symlink" else ""
    return f"{node.type_char()}{node.mode_string()} {links} {owner} {group} {size_text} {stamp} {name}{suffix}"


def _sort_key(session, directory: str, name: str):
    path = posixpath.join(directory, name)
    return (0 if session.vfs.is_dir(path) else 1, name.lower())


@command("pwd")
def cmd_pwd(ctx: CommandContext) -> CommandResult:
    return CommandResult(stdout=ctx.session.cwd)


@command("cd")
def cmd_cd(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    target = ctx.args[0] if ctx.args else session.home
    echo = ""
    if target == "-":
        target = session.olwpwd
        echo = target
    path = session.vfs.normalize(target, session.cwd)
    try:
        real = session.vfs.resolve(path)
    except VFSError:
        return ctx.fail("sandbox.errors.no_such_file", cmd="cd", path=target)
    if not session.vfs.is_dir(real):
        return ctx.fail("sandbox.errors.not_a_directory", cmd="cd", path=target)
    session.olwpwd = session.cwd
    session.cwd = real
    session.env["OLDPWD"] = session.olwpwd
    session.env["PWD"] = session.cwd
    return CommandResult(stdout=echo)


@command("ls")
def cmd_ls(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    show_all = flag(flags, "a")
    almost_all = flag(flags, "A")
    long_format = flag(flags, "l")
    human = flag(flags, "h")
    targets: Iterable[str] = operands or [session.cwd]
    lines: list[str] = []
    multiple = len(list(targets)) > 1

    for target in targets:
        path = session.vfs.normalize(target, session.cwd)
        try:
            real = session.vfs.resolve(path)
            node = session.vfs.get(real)
        except VFSError:
            lines.append(ctx.msg("sandbox.errors.no_such_file", cmd="ls", path=target))
            continue

        if node.kind != "dir":
            if long_format:
                lines.append(_long_line(session, posixpath.basename(real) or real, real, node, human))
            else:
                lines.append(target)
            continue

        entries = session.vfs.listdir(real)
        if show_all:
            entries = [".", "..", *entries]
        elif almost_all:
            entries = entries
        else:
            entries = [entry for entry in entries if not entry.startswith(".")]
        if multiple:
            if lines:
                lines.append("")
            lines.append(f"{target}:")
        if long_format:
            total = sum(
                (session.vfs.get(posixpath.join(real, entry)).size // 1024) + 4
                for entry in entries
                if entry not in {".", ".."}
            )
            lines.append(f"total {total}")
            for entry in entries:
                child = real if entry == "." else posixpath.dirname(real) if entry == ".." else posixpath.join(real, entry)
                try:
                    child_node = session.vfs.get(child)
                except VFSError:
                    continue
                lines.append(_long_line(session, entry, child, child_node, human))
        else:
            entries = sorted(entries, key=lambda name: _sort_key(session, real, name) if name not in {".", ".."} else (0, name))
            lines.append("  ".join(entries) if entries else "")
    return CommandResult(stdout="\n".join(lines))


@command("mkdir")
def cmd_mkdir(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    if not operands:
        return ctx.fail("sandbox.errors.missing_operand", cmd="mkdir")
    parents = flag(flags, "p")
    errors: list[str] = []
    for operand in operands:
        path = session.vfs.normalize(operand, session.cwd)
        mode = 0o777 & ~session.umask_value
        try:
            session.vfs.mkdir(path, mode=mode, parents=parents)
        except VFSExists:
            if not parents:
                errors.append(ctx.msg("sandbox.errors.exists", cmd="mkdir", path=operand))
        except VFSNotFound:
            errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="mkdir", path=operand))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.permission_denied", cmd="mkdir", path=operand))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


@command("touch")
def cmd_touch(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="touch")
    errors = []
    for operand in ctx.args:
        try:
            session.vfs.touch(session.vfs.normalize(operand, session.cwd))
        except VFSNotFound:
            errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="touch", path=operand))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.permission_denied", cmd="touch", path=operand))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


def _copy_entry(session, source: str, destination: str, recursive: bool) -> None:
    node = session.vfs.get(source)
    if node.kind == "dir":
        if not recursive:
            raise VFSIsADirectory(source)
        session.vfs.mkdir(destination, mode=node.mode)
        for name in session.vfs.listdir(source):
            _copy_entry(session, posixpath.join(source, name), posixpath.join(destination, name), recursive)
        return
    if node.kind == "symlink":
        session.vfs.symlink(node.target or "", destination)
        return
    session.vfs.write(destination, node.content)


@command("cp")
def cmd_cp(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    recursive = flag(flags, "r", "R", "a")
    if len(operands) < 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="cp")
    *sources, destination = operands
    dest_path = session.vfs.normalize(destination, session.cwd)
    dest_is_dir = False
    try:
        dest_is_dir = session.vfs.is_dir(session.vfs.resolve(dest_path))
    except VFSError:
        dest_is_dir = False
    if len(sources) > 1 and not dest_is_dir:
        return ctx.fail("sandbox.errors.target_is_not_directory", cmd="cp", path=destination)

    for source in sources:
        source_path = session.vfs.normalize(source, session.cwd)
        try:
            real_source = session.vfs.resolve(source_path)
            target = posixpath.join(dest_path, posixpath.basename(real_source)) if dest_is_dir else dest_path
            if real_source == target:
                return ctx.fail("sandbox.errors.same_file", cmd="cp", path=source, target=destination)
            _copy_entry(session, real_source, target, recursive)
        except VFSNotFound:
            return CommandResult(
                stderr=ctx.msg("sandbox.errors.no_such_file", cmd="cp", path=source), exit_code=1
            )
        except VFSIsADirectory:
            return CommandResult(
                stderr=ctx.msg("sandbox.errors.omitting_directory", cmd="cp", path=source), exit_code=1
            )
        except VFSError:
            return CommandResult(
                stderr=ctx.msg("sandbox.errors.permission_denied", cmd="cp", path=destination), exit_code=1
            )
    return CommandResult()


@command("mv")
def cmd_mv(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if len(ctx.args) < 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="mv")
    *sources, destination = ctx.args
    dest_path = session.vfs.normalize(destination, session.cwd)
    try:
        dest_is_dir = session.vfs.is_dir(session.vfs.resolve(dest_path))
    except VFSError:
        dest_is_dir = False
    if len(sources) > 1 and not dest_is_dir:
        return ctx.fail("sandbox.errors.target_is_not_directory", cmd="mv", path=destination)
    for source in sources:
        source_path = session.vfs.normalize(source, session.cwd)
        try:
            real_source = session.vfs.resolve(source_path)
            target = posixpath.join(dest_path, posixpath.basename(real_source)) if dest_is_dir else dest_path
            session.vfs.rename(real_source, target)
        except VFSNotFound:
            return CommandResult(
                stderr=ctx.msg("sandbox.errors.no_such_file", cmd="mv", path=source), exit_code=1
            )
        except VFSError:
            return CommandResult(
                stderr=ctx.msg("sandbox.errors.permission_denied", cmd="mv", path=destination), exit_code=1
            )
    return CommandResult()


@command("rm")
def cmd_rm(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    recursive = flag(flags, "r", "R")
    force = flag(flags, "f")
    if not operands:
        return ctx.fail("sandbox.errors.missing_operand", cmd="rm")
    errors: list[str] = []
    for operand in operands:
        path = session.vfs.normalize(operand, session.cwd)
        try:
            if session.vfs.is_dir(session.vfs.resolve(path)) and not recursive:
                errors.append(ctx.msg("sandbox.errors.is_a_directory", cmd="rm", path=operand))
                continue
            session.vfs.remove(path, recursive=recursive)
        except VFSNotFound:
            if not force:
                errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="rm", path=operand))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.permission_denied", cmd="rm", path=operand))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


@command("rmdir")
def cmd_rmdir(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="rmdir")
    errors = []
    for operand in ctx.args:
        try:
            session.vfs.rmdir(session.vfs.normalize(operand, session.cwd))
        except VFSNotFound:
            errors.append(ctx.msg("sandbox.errors.no_such_file", cmd="rmdir", path=operand))
        except VFSError:
            errors.append(ctx.msg("sandbox.errors.not_empty", cmd="rmdir", path=operand))
    if errors:
        return CommandResult(stderr="\n".join(errors), exit_code=1)
    return CommandResult()


@command("ln")
def cmd_ln(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    symbolic = flag(flags, "s")
    if len(operands) != 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="ln")
    target, link = operands
    if not symbolic:
        return CommandResult(
            stderr=ctx.msg("sandbox.errors.hardlinks_not_simulated"), exit_code=1
        )
    try:
        session.vfs.symlink(target, session.vfs.normalize(link, session.cwd))
    except VFSExists:
        return ctx.fail("sandbox.errors.exists", cmd="ln", path=link)
    except VFSError:
        return ctx.fail("sandbox.errors.permission_denied", cmd="ln", path=link)
    return CommandResult()


@command("stat")
def cmd_stat(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="stat")
    blocks = []
    for operand in ctx.args:
        path = session.vfs.normalize(operand, session.cwd)
        try:
            real = session.vfs.resolve(path)
            node = session.vfs.get(real)
        except VFSError:
            return ctx.fail("sandbox.errors.no_such_file", cmd="stat", path=operand)
        kind = {"file": "regular file", "dir": "directory", "symlink": "symbolic link"}[node.kind]
        lines = [
            f"  File: {operand}",
            f"  Size: {node.size:<12} Blocks: {max(1, node.size // 512):<8} IO Block: 4096   {kind}",
            f"Access: ({_mode_str(node.mode)}/{node.mode_string()})  Uid: ({node.uid:>5}/{session.user_name(node.uid)})   Gid: ({node.gid:>5}/{session.group_name(node.gid)})",
            f"Modify: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(node.mtime))}",
        ]
        blocks.append("\n".join(lines))
    return CommandResult(stdout="\n".join(blocks))


@command("file")
def cmd_file(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="file")
    lines = []
    for operand in ctx.args:
        path = session.vfs.normalize(operand, session.cwd)
        try:
            node = session.vfs.get(path)
            real = session.vfs.resolve(path)
        except VFSError:
            lines.append(f"{operand}: cannot open (No such file or directory)")
            continue
        if node.kind == "symbolic link":
            lines.append(f"{operand}: symbolic link to {node.target}")
            continue
        described = session.vfs.get(real)
        if described.kind == "dir":
            lines.append(f"{operand}: directory")
        elif not described.content:
            lines.append(f"{operand}: empty")
        elif described.content.startswith("#!"):
            interpreter = described.content.splitlines()[0][2:].strip()
            lines.append(f"{operand}: script, {interpreter} text executable")
        else:
            lines.append(f"{operand}: ASCII text")
    return CommandResult(stdout="\n".join(lines))


@command("find")
def cmd_find(ctx: CommandContext) -> CommandResult:
    import fnmatch

    session = ctx.session
    args = list(ctx.args)
    start = "."
    if args and not args[0].startswith("-"):
        start = args.pop(0)
    name_pattern = ""
    kind = ""
    index = 0
    while index < len(args):
        token = args[index]
        if token in {"-name", "-iname"} and index + 1 < len(args):
            name_pattern = args[index + 1]
            index += 2
            continue
        if token == "-type" and index + 1 < len(args):
            kind = args[index + 1]
            index += 2
            continue
        index += 1

    base = session.vfs.normalize(start, session.cwd)
    try:
        real = session.vfs.resolve(base)
    except VFSError:
        return ctx.fail("sandbox.errors.no_such_file", cmd="find", path=start)

    results: list[str] = []
    for path, node in session.vfs.walk(real):
        simple = posixpath.basename(path) or path
        if name_pattern and not fnmatch.fnmatchcase(simple, name_pattern):
            continue
        if kind == "f" and node.kind != "file":
            continue
        if kind == "d" and node.kind != "dir":
            continue
        if start == ".":
            results.append("." if path == real else posixpath.relpath(path, real))
        else:
            results.append(start if path == real else posixpath.join(start.rstrip("/"), posixpath.relpath(path, real)))
    return CommandResult(stdout="\n".join(results))
