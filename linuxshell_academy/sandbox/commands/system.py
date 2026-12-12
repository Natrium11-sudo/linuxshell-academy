"""Processes, disks, services and shell builtins."""

from __future__ import annotations

import posixpath
import time
from typing import Any

from ...utils.text import human_size
from ..policy import BIN_DIRS
from ..vfs import VFSError
from .registry import CommandContext, CommandResult, command, flag, flag_value, split_options

_DEFAULT_PROCESSES = [
    {"pid": 1, "tty": "?", "time": "00:00:02", "cmd": "/sbin/init"},
    {"pid": 412, "tty": "?", "time": "00:00:00", "cmd": "/usr/bin/NetworkManager"},
    {"pid": 731, "tty": "tty1", "time": "00:00:00", "cmd": "-bash"},
]

_DEFAULT_SERVICES = [
    {
        "name": "systemd-journald.service",
        "load": "loaded",
        "active": "active",
        "sub": "running",
        "description": {"en": "Journal Service", "de": "Journal-Dienst"},
    }
]

_DEFAULT_DISKS = [
    {"filesystem": "/dev/sda2", "size": "120G", "used": "38G", "avail": "76G", "mount": "/"},
]


@command("ps")
def cmd_ps(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    processes = session.system.get("processes") or _DEFAULT_PROCESSES
    header = "    PID TTY          TIME CMD"
    rows = [header]
    for process in processes:
        rows.append(
            f"{int(str(process.get('pid', 0))):>7} {str(process.get('tty', '?')):<8} "
            f"{str(process.get('time', '00:00:00')):>8} {process.get('cmd', '')}"
        )
    return CommandResult(stdout="\n".join(rows))


@command("kill")
def cmd_kill(ctx: CommandContext) -> CommandResult:
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="kill")
    pid = ctx.args[-1]
    if pid in {"1"}:
        return CommandResult(stderr=f"kill: ({pid}) - Operation not permitted", exit_code=1)
    if not pid.isdigit():
        return CommandResult(stderr=f"kill: {pid}: arguments must be process or job IDs", exit_code=1)
    return CommandResult(stderr=f"kill: ({pid}) - simulated: process would receive SIGTERM")


@command("df")
def cmd_df(ctx: CommandContext) -> CommandResult:
    disks = ctx.session.system.get("disks") or _DEFAULT_DISKS
    rows = ["Filesystem      Size  Used Avail Use% Mounted on"]
    for disk in disks:
        rows.append(
            f"{str(disk.get('filesystem', '')):<15} {str(disk.get('size', '')):>4} "
            f"{str(disk.get('used', '')):>5} {str(disk.get('avail', '')):>5} "
            f"{str(disk.get('use', '32%')):>4} {disk.get('mount', '/')}"
        )
    return CommandResult(stdout="\n".join(rows))


def _directory_size(session, path: str) -> int:
    total = 0
    for _node_path, node in session.vfs.walk(path):
        if node.kind == "file":
            total += max(1, node.size // 4096) * 4096
    return total


@command("du")
def cmd_du(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    human = flag(flags, "h")
    summary = flag(flags, "s")
    targets = operands or ["."]
    rows: list[str] = []
    for operand in targets:
        path = session.vfs.normalize(operand, session.cwd)
        try:
            real = session.vfs.resolve(path)
        except VFSError:
            return ctx.fail("sandbox.errors.no_such_file", cmd="du", path=operand)
        if summary or not session.vfs.is_dir(real):
            size = _directory_size(session, real) if session.vfs.is_dir(real) else session.vfs.get(real).size
            rows.append(f"{human_size(size) if human else size}\t{operand}")
            continue
        for child_path, node in session.vfs.walk(real):
            size = _directory_size(session, child_path) if node.kind == "dir" else node.size
            relative = "." if child_path == real else posixpath.join(operand, posixpath.relpath(child_path, real))
            rows.append(f"{human_size(size) if human else size}\t{relative}")
    return CommandResult(stdout="\n".join(rows))


@command("free")
def cmd_free(ctx: CommandContext) -> CommandResult:
    memory = ctx.session.system.get("memory") or {
        "total_mb": 7936,
        "used_mb": 2140,
        "free_mb": 4100,
        "available_mb": 5200,
    }
    total = int(memory.get("total_mb", 0))
    used = int(memory.get("used_mb", 0))
    free = int(memory.get("free_mb", 0))
    available = int(memory.get("available_mb", free))
    header = "               total        used        free      shared  buff/cache   available"
    row = f"Mem:       {total:>9} {used:>11} {free:>11} {0:>11} {max(0, total - used - free):>11} {available:>11}"
    swap = "Swap:              0           0           0"
    return CommandResult(stdout="\n".join([header, row, swap]))


@command("uname")
def cmd_uname(ctx: CommandContext) -> CommandResult:
    system = ctx.session.system
    kernel = str(system.get("kernel", "6.12.4-arch1-1"))
    _, flags, _ = split_options(ctx.args)
    if flag(flags, "a"):
        host = system.get("hostname", "linuxshell")
        return CommandResult(stdout=f"Linux {host} {kernel} #1 SMP PREEMPT_DYNAMIC x86_64 GNU/Linux")
    if flag(flags, "r"):
        return CommandResult(stdout=kernel)
    if flag(flags, "m"):
        return CommandResult(stdout="x86_64")
    return CommandResult(stdout="Linux")


@command("uptime")
def cmd_uptime(ctx: CommandContext) -> CommandResult:
    uptime = int(ctx.session.system.get("uptime_seconds", 7260))
    hours, remainder = divmod(uptime, 3600)
    minutes = remainder // 60
    clock = time.strftime("%H:%M:%S")
    return CommandResult(
        stdout=f" {clock} up {hours}:{minutes:02d},  1 user,  load average: 0.14, 0.09, 0.03"
    )


@command("systemctl")
def cmd_systemctl(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    services: list[dict[str, Any]] = session.system.get("services") or _DEFAULT_SERVICES
    args = list(ctx.args)
    sub = args.pop(0) if args else "list-units"
    if sub == "status" and args:
        name = args[0]
        for service in services:
            if str(service.get("name", "")).startswith(name.removesuffix(".service")):
                description = service.get("description", {})
                text = description.get(session.locale) if isinstance(description, dict) else str(description)
                active = service.get("active", "inactive")
                return CommandResult(
                    stdout=(
                        f"● {service.get('name')} - {text}\n"
                        f"     Loaded: {service.get('load', 'loaded')} (1; preset: enabled)\n"
                        f"     Active: {active} ({service.get('sub', 'running')})\n"
                        f"       Docs: man:{str(service.get('name', '')).replace('.service', '')}(8)"
                    )
                )
        return CommandResult(stderr=f"Unit {name} could not be found.", exit_code=4)
    if sub in {"status"}:
        return ctx.fail("sandbox.errors.missing_operand", cmd="systemctl")
    if sub in {"list-units", "list-unit-files", "start", "stop", "restart", "enable", "disable", "is-active"}:
        if sub in {"start", "stop", "restart", "enable", "disable"}:
            return CommandResult(
                stderr=f"systemctl: '{sub}' needs root and is not simulated in the practice environment"
            )
        if sub == "is-active":
            return CommandResult(stdout="active")
        rows = ["UNIT                          LOAD   ACTIVE SUB     DESCRIPTION"]
        for service in services:
            description = service.get("description", {})
            text = description.get(session.locale) if isinstance(description, dict) else str(description)
            rows.append(
                f"{str(service.get('name', '')):<29} {str(service.get('load', 'loaded')):<6} "
                f"{str(service.get('active', 'inactive')):<6} {str(service.get('sub', 'dead')):<7} {text}"
            )
        return CommandResult(stdout="\n".join(rows))
    return ctx.fail("sandbox.errors.invalid_option", cmd="systemctl", option=sub)


@command("journalctl")
def cmd_journalctl(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, _ = split_options(ctx.args, with_value="nu")
    entries: list[dict[str, Any]] = session.system.get("journal") or []
    unit = flag_value(flags, "u", default="")
    limit = flag_value(flags, "n", default="")
    selected = [
        entry
        for entry in entries
        if not unit or str(entry.get("unit", "")).startswith(unit.removesuffix(".service"))
    ]
    if limit.isdigit():
        selected = selected[-int(limit):]
    if not selected:
        return CommandResult(stdout="-- No entries --")
    clock = time.strftime("%b %d %H:%M:%S")
    rows = [f"{clock} linuxshell {entry.get('unit', 'systemd[1]')}: {entry.get('message', '')}" for entry in selected]
    return CommandResult(stdout="\n".join(rows))


@command("which")
def cmd_which(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="which")
    rows: list[str] = []
    missing = False
    for name in ctx.args:
        found = ""
        for directory in session.bin_dirs() or BIN_DIRS:
            candidate = posixpath.join(directory, name)
            if session.vfs.exists(candidate):
                found = candidate
                break
        if found:
            rows.append(found)
        else:
            missing = True
    if missing:
        return CommandResult(stdout="\n".join(rows), exit_code=1)
    return CommandResult(stdout="\n".join(rows))


@command("whereis")
def cmd_whereis(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    rows = []
    for name in ctx.args:
        binary = ""
        for directory in session.bin_dirs() or BIN_DIRS:
            candidate = posixpath.join(directory, name)
            if session.vfs.exists(candidate):
                binary = candidate
                break
        rows.append(f"{name}: {binary} /usr/share/man/man1/{name}.1.gz")
    return CommandResult(stdout=" ".join(rows))


@command("history")
def cmd_history(ctx: CommandContext) -> CommandResult:
    rows = [f"{record.index:>4}  {record.line}" for record in ctx.session.history]
    return CommandResult(stdout="\n".join(rows))


@command("alias")
def cmd_alias(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return CommandResult(stdout="\n".join(f"alias {name}='{value}'" for name, value in sorted(session.aliases.items())))
    rows = []
    for item in ctx.args:
        name, separator, value = item.partition("=")
        if not separator:
            if name in session.aliases:
                rows.append(f"alias {name}='{session.aliases[name]}'")
            else:
                return CommandResult(stderr=f"bash: alias: {name}: not found", exit_code=1)
            continue
        session.aliases[name] = value
        rows.append(f"alias {name}='{value}'")
    return CommandResult(stdout="\n".join(rows))


@command("unalias")
def cmd_unalias(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if ctx.args and ctx.args[0] == "-a":
        session.aliases.clear()
        return CommandResult()
    for name in ctx.args:
        session.aliases.pop(name, None)
    return CommandResult()


@command("export")
def cmd_export(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return CommandResult(stdout="\n".join(f"declare -x {key}=\"{value}\"" for key, value in sorted(session.env.items())))
    for item in ctx.args:
        name, separator, value = item.partition("=")
        if not separator:
            return CommandResult(stderr=f"bash: export: `{name}': not a valid identifier", exit_code=1)
        if not name.replace("_", "").isalnum():
            return CommandResult(stderr=f"bash: export: `{name}': not a valid identifier", exit_code=1)
        session.env[name] = value
    return CommandResult()


@command("env")
def cmd_env(ctx: CommandContext) -> CommandResult:
    return CommandResult(stdout="\n".join(f"{key}={value}" for key, value in sorted(ctx.session.env.items())))


@command("unset")
def cmd_unset(ctx: CommandContext) -> CommandResult:
    for name in ctx.args:
        ctx.session.env.pop(name, None)
        ctx.session.aliases.pop(name, None)
    return CommandResult()


@command("clear")
def cmd_clear(ctx: CommandContext) -> CommandResult:
    return CommandResult(clear_screen=True)


@command("sudo", "su", "doas")
def cmd_sudo(ctx: CommandContext) -> CommandResult:
    message = ctx.msg("sandbox.sudo.refused") + "\n" + ctx.msg("sandbox.sudo.explanation")
    return CommandResult(stderr=message, exit_code=1)
