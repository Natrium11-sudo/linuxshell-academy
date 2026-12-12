"""Offline help: ``man``, ``whatis``, ``apropos``.

Bundled short manuals come from the command reference (always available). If the
user enabled it, ``man`` may fall back to the system man pages through a fixed
argument list — never a shell — with a short timeout. With the optional AI
assistant enabled, ``man --ask`` answers a question and ``man --learn`` writes a
new, validated lesson.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from .registry import CommandContext, CommandResult, command

_SAFE_NAME = re.compile(r"^[A-Za-z0-9._+-]+$")

_AI_FLAGS = {"--ask": True, "-a": True, "--learn": False, "-l": False}


@command("man")
def cmd_man(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="man")
    if ctx.args[0] in {"--ai", "--status"}:
        return _ai_status(ctx)
    if ctx.args[0] in _AI_FLAGS:
        return _ai_man(ctx, ctx.args[0], " ".join(ctx.args[1:]).strip())
    name = ctx.args[0]
    if not _SAFE_NAME.fullmatch(name):
        return CommandResult(stderr=f"man: invalid page name: {name}", exit_code=1)
    bundled = session.reference.manpages.get(name)
    if bundled:
        return CommandResult(stdout=bundled)
    if session.use_real_man:
        real = _system_man(name)
        if real:
            return CommandResult(stdout=real)
    return CommandResult(stderr=f"No manual entry for {name}", exit_code=16)


def _ai_service(ctx: CommandContext):
    service = getattr(ctx.session, "ai", None)
    if service is None or not service.enabled:
        return None
    return service


def _ai_status(ctx: CommandContext) -> CommandResult:
    service = _ai_service(ctx)
    if service is None:
        return CommandResult(stderr=ctx.msg("sandbox.ai.disabled"), exit_code=1)
    try:
        config_ = service.client().config
    except Exception as exc:  # noqa: BLE001 - report configuration problems
        return CommandResult(stderr=ctx.msg("sandbox.ai.failed", error=str(exc)), exit_code=1)
    return CommandResult(
        stdout=ctx.msg(
            "sandbox.ai.status",
            endpoint=config_.endpoint(),
            model=config_.model or "—",
            path=str(service.lessons_dir),
        )
    )


def _ai_man(ctx: CommandContext, flag: str, query: str) -> CommandResult:
    from ...ai.client import AIError

    service = _ai_service(ctx)
    if service is None:
        return CommandResult(stderr=ctx.msg("sandbox.ai.disabled"), exit_code=1)
    if not query:
        return CommandResult(stderr=ctx.msg("sandbox.ai.missing_argument", flag=flag), exit_code=1)
    try:
        if _AI_FLAGS[flag]:
            return CommandResult(stdout=service.ask(query, ctx.session.locale))
        lesson = service.create_lesson(query, ctx.session.locale)
    except AIError as exc:
        return CommandResult(stderr=ctx.msg("sandbox.ai.failed", error=str(exc)), exit_code=1)
    except OSError as exc:
        return CommandResult(stderr=ctx.msg("sandbox.ai.failed", error=str(exc)), exit_code=1)
    return CommandResult(
        stdout=ctx.msg(
            "sandbox.ai.created",
            id=lesson.id,
            title=lesson.title.get(ctx.session.locale),
            path=str(service.lessons_dir / f"{lesson.id}.yaml"),
        )
    )


def _system_man(name: str) -> str:
    """Read the real man page, read-only and without a shell."""
    executable = shutil.which("man")
    if not executable:
        return ""
    env = dict(os.environ)
    env.update({"MANPAGER": "cat", "PAGER": "cat", "MANWIDTH": "78", "LC_ALL": "C"})
    try:
        completed = subprocess.run(
            [executable, "--nh", "--nj", "-P", "cat", name],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout


@command("whatis")
def cmd_whatis(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="whatis")
    rows = []
    missing = False
    for name in ctx.args:
        short = session.reference.short.get(name)
        if short:
            rows.append(f"{name} (1) - {short}")
        else:
            missing = True
            rows.append(f"{name}: nothing appropriate.")
    return CommandResult(stdout="\n".join(rows), exit_code=0 if not missing else 1)


@command("apropos")
def cmd_apropos(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="apropos")
    needle = " ".join(ctx.args).lower()
    rows = [
        f"{name} (1) - {short}"
        for name, short in sorted(session.reference.short.items())
        if needle in name.lower() or needle in short.lower()
    ]
    if not rows:
        return CommandResult(stderr=f"{needle}: nothing appropriate.", exit_code=1)
    return CommandResult(stdout="\n".join(rows))


@command("help")
def cmd_help(ctx: CommandContext) -> CommandResult:
    return CommandResult(
        stdout=(
            "LinuxShell Academy practice shell\n\n"
            "Supported here: navigation, files, text tools, permissions, processes,\n"
            "package management (simulated) and offline help.\n"
            "Press F1 for the lesson hint, F5 to check the task, F8 to reset the environment.\n"
            "Type `man <command>` for a short manual page.\n"
            "With the optional AI assistant (F4) enabled: `man --ask <question>` and\n"
            "`man --learn <topic>` (writes a new lesson into your lesson directory)."
        )
    )
