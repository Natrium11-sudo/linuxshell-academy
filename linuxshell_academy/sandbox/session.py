"""The practice shell session: expansion, dispatch, history, persistence."""

from __future__ import annotations

import fnmatch
import posixpath
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..utils.paths import display_path

# Importing the command modules registers them in the registry. Each import
# needs its own F401 marker, otherwise the linter drops the registration.
from .commands import filesystem as _filesystem  # noqa: F401
from .commands import package_sim as _package_sim  # noqa: F401
from .commands import pacman_sim as _pacman_sim  # noqa: F401
from .commands import permissions as _permissions  # noqa: F401
from .commands import registry  # noqa: E402
from .commands import system as _system  # noqa: F401
from .commands import text as _text  # noqa: F401
from .commands import tooling as _tooling  # noqa: F401
from .commands.registry import CommandContext, CommandResult, format_error, internal_error
from .lexer import ShellSyntaxError, Word, tokenize
from .messages import fallback_message
from .policy import BIN_DIRS
from .safety import SafetyPattern, SafetyScanner
from .shellparser import Pipeline, SimpleCommand, parse
from .vfs import VFS, VFSError


@dataclass
class CommandRecord:
    """One executed command, used by the checker and by ``history``."""

    index: int
    line: str
    argv: list[str]
    exit_code: int
    stdout: str
    stderr: str
    cwd_before: str
    cwd_after: str


@dataclass
class ExecutionResult:
    """Aggregate result of one entered line."""

    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    records: list[CommandRecord] = field(default_factory=list)
    blocked: SafetyPattern | None = None
    warnings: list[SafetyPattern] = field(default_factory=list)
    clear_screen: bool = False


@dataclass
class ReferenceData:
    """Offline help for ``man``/``whatis``/``apropos``."""

    manpages: Mapping[str, str] = field(default_factory=dict)
    short: Mapping[str, str] = field(default_factory=dict)


class SandboxSession:
    """A simulated shell over a virtual filesystem.

    The session is the single source of truth for the exercise state: current
    directory, environment, aliases, command history, and the simulated package
    manager state. It can be snapshotted and restored at any time.
    """

    def __init__(
        self,
        vfs: VFS,
        cwd: str = "/home/learner",
        env: Mapping[str, str] | None = None,
        *,
        system: Mapping[str, Any] | None = None,
        sim_state: Mapping[str, Any] | None = None,
        msg: Callable[..., str] | None = None,
        safety: SafetyScanner | None = None,
        reference: ReferenceData | None = None,
        use_real_man: bool = True,
        ai: Any | None = None,
    ) -> None:
        self.vfs = vfs
        self.cwd = cwd if vfs.is_dir(cwd) else "/"
        self.env: dict[str, str] = {
            "HOME": "/home/learner",
            "USER": "learner",
            "SHELL": "/bin/bash",
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "PWD": self.cwd,
            "LANG": "en_US.UTF-8",
            "TERM": "xterm-256color",
        }
        if env:
            self.env.update({str(k): str(v) for k, v in env.items()})
        self.aliases: dict[str, str] = {}
        self.history: list[CommandRecord] = []
        self.sim_state: dict[str, Any] = dict(sim_state or {})
        self.system: dict[str, Any] = dict(system or {})
        self.reference = reference or ReferenceData()
        self.use_real_man = use_real_man
        self.ai = ai
        self._msg = msg or fallback_message
        self.safety = safety or SafetyScanner()
        self.last_result = ExecutionResult()
        self.olwpwd = self.env.get("HOME", "/home/learner")
        self.umask_value = 0o022
        self.locale = "en"

    # ------------------------------------------------------------------ helpers
    def msg(self, key: str, /, **params: object) -> str:
        return self._msg(key, **params)

    @property
    def home(self) -> str:
        return self.env.get("HOME", "/home/learner")

    @property
    def prompt(self) -> str:
        return f"{self.env.get('USER', 'learner')}@linuxshell:{display_path(self.cwd, self.home)}$ "

    def user_name(self, uid: int) -> str:
        return {0: "root", 1000: "learner"}.get(uid, str(uid))

    def group_name(self, gid: int) -> str:
        return {0: "root", 1000: "learner"}.get(gid, str(gid))

    def bin_dirs(self) -> tuple[str, ...]:
        path = self.env.get("PATH", "")
        dirs = tuple(part for part in path.split(":") if part.startswith("/"))
        return dirs or BIN_DIRS

    # ---------------------------------------------------------------- expansion
    def _variable(self, name: str) -> str:
        if name == "?":
            return str(self.last_exit_code())
        if name == "$":
            return "1"
        return self.env.get(name, "")

    def _expand_variables(self, text: str) -> str:
        result: list[str] = []
        index = 0
        length = len(text)
        while index < length:
            char = text[index]
            if char != "$":
                result.append(char)
                index += 1
                continue
            if index + 1 >= length:
                result.append("$")
                break
            nxt = text[index + 1]
            if nxt == "{":
                end = text.find("}", index + 2)
                if end == -1:
                    result.append(text[index:])
                    break
                result.append(self._variable(text[index + 2 : end]))
                index = end + 1
                continue
            if nxt == "(":
                raise ShellSyntaxError("sandbox.syntax.command_substitution_not_supported")
            match = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[0-9?$#@!*-]", text[index + 1 :])
            if match:
                result.append(self._variable(match.group(0)))
                index += 1 + len(match.group(0))
                continue
            result.append("$")
            index += 1
        return "".join(result)

    def expand_word(self, word: Word) -> list[str]:
        parts: list[str] = []
        first_is_tilde = bool(word.segments) and not word.segments[0].quoted and word.segments[0].text.startswith("~")
        for position, segment in enumerate(word.segments):
            text = self._expand_variables(segment.text) if segment.expand else segment.text
            if position == 0 and first_is_tilde:
                if text == "~":
                    text = self.home
                elif text.startswith("~/"):
                    text = self.home + text[1:]
            parts.append(text)
        value = "".join(parts)
        if word.has_glob and any(char in value for char in "*?["):
            matches = self._glob(value)
            if matches:
                return matches
        return [value] if value or word.segments else []

    def _glob(self, pattern: str) -> list[str]:
        absolute = pattern if pattern.startswith("/") else posixpath.join(self.cwd, pattern)
        matches = [path for path in sorted(self.vfs.nodes) if fnmatch.fnmatchcase(path, absolute)]
        if not pattern.startswith("/"):
            matches = [posixpath.relpath(path, self.cwd) for path in matches]
        return matches

    # ------------------------------------------------------------------ running
    def last_exit_code(self) -> int:
        return self.last_result.exit_code if self.history else 0

    def run(self, line: str) -> ExecutionResult:
        """Execute one entered line and record it in the history."""
        raw = line.rstrip("\n")
        if not raw.strip():
            return ExecutionResult()

        hits = self.safety.scan(raw)
        blocking = next((hit for hit in hits if hit.severity == "critical"), None)
        if blocking is not None:
            message = self._safety_message(blocking)
            result = ExecutionResult(
                stderr=message, exit_code=1, blocked=blocking, warnings=hits
            )
            self.last_result = result
            return result

        try:
            command_line = parse(raw, self.expand_word)
        except ShellSyntaxError as exc:
            result = ExecutionResult(stderr=self.msg(exc.key, **exc.params), exit_code=2)
            self.last_result = result
            return result

        result = ExecutionResult(warnings=hits)
        for job in command_line.jobs:
            exit_code = 0
            for operator, pipeline in job.pipelines:
                if operator == "&&" and exit_code != 0:
                    continue
                if operator == "||" and exit_code == 0:
                    continue
                exit_code = self._run_pipeline(pipeline, raw, result)
        result.exit_code = exit_code if command_line.jobs else 0
        self.last_result = result
        return result

    def _safety_message(self, pattern: SafetyPattern) -> str:
        title = pattern.title.get(self.locale) if pattern.title else pattern.id
        why = pattern.why.get(self.locale) if pattern.why else ""
        safer = pattern.safer.get(self.locale) if pattern.safer else ""
        parts = [self.msg("safety.blocked.title", title=title)]
        if why:
            parts.append(why)
        if safer:
            parts.append(self.msg("safety.blocked.safer", advice=safer))
        return "\n".join(parts)

    def _run_pipeline(self, pipeline: Pipeline, raw_line: str, aggregate: ExecutionResult) -> int:
        stdin = ""
        exit_code = 0
        for index, command in enumerate(pipeline.commands):
            result = self._run_simple(command, stdin, raw_line)
            if result.clear_screen:
                aggregate.clear_screen = True
            if index == len(pipeline.commands) - 1:
                aggregate.stdout += result.stdout
            else:
                stdin = result.stdout
            aggregate.stderr += result.stderr
            exit_code = result.exit_code
        return exit_code

    def _run_simple(self, command: SimpleCommand, stdin: str, raw_line: str) -> CommandResult:
        before = self.cwd
        stdin_data = stdin
        for redirect in command.redirects:
            if redirect.op == "<":
                try:
                    stdin_data = self.vfs.read(self._absolute(redirect.target))
                except VFSError:
                    return CommandResult(
                        stderr=self.msg("sandbox.errors.no_such_file", cmd=command.argv[0], path=redirect.target),
                        exit_code=1,
                    )

        argv = self._apply_aliases(list(command.argv))
        completed = self._dispatch(argv, stdin_data)

        for redirect in command.redirects:
            target = self._absolute(redirect.target)
            try:
                if redirect.op in {">", ">>", "&>", "&>>"}:
                    append = redirect.op.endswith(">>")
                    payload = completed.stdout
                    if redirect.op.startswith("&"):
                        payload += completed.stderr
                    self.vfs.write(target, payload, append=append)
                    if redirect.op.startswith("&"):
                        completed.stderr = ""
                    else:
                        completed.stdout = ""
                elif redirect.op in {"2>", "2>>"}:
                    self.vfs.write(target, completed.stderr, append=redirect.op.endswith(">>"))
                    completed.stderr = ""
            except VFSError as exc:
                error = format_error(CommandContext(self, [argv[0]]), exc)
                completed.stderr += ("" if not completed.stderr else "\n") + error.stderr
                completed.exit_code = 1

        record = CommandRecord(
            index=len(self.history) + 1,
            line=raw_line.strip(),
            argv=argv,
            exit_code=completed.exit_code,
            stdout=completed.stdout,
            stderr=completed.stderr,
            cwd_before=before,
            cwd_after=self.cwd,
        )
        self.history.append(record)
        return completed

    def _dispatch(self, argv: list[str], stdin: str) -> CommandResult:
        if not argv:
            return CommandResult()
        name = argv[0]
        handler = registry.get(name)
        context = CommandContext(self, argv, stdin)
        if handler is None:
            return self._unknown_command(context)
        try:
            return handler(context)
        except VFSError as exc:
            return format_error(context, exc)
        except ShellSyntaxError as exc:
            return CommandResult(stderr=self.msg(exc.key, **exc.params), exit_code=1)
        except Exception as exc:  # noqa: BLE001 - never crash the TUI
            return internal_error(context, exc)

    def _unknown_command(self, ctx: CommandContext) -> CommandResult:
        from .policy import EXPLAINED

        name = ctx.name
        hint_key = EXPLAINED.get(name, "sandbox.unavailable.generic")
        return CommandResult(
            stderr=ctx.msg("sandbox.unavailable.command", name=name, hint=ctx.msg(hint_key)),
            exit_code=127,
        )

    def _apply_aliases(self, argv: list[str]) -> list[str]:
        rounds = 0
        while argv and argv[0] in self.aliases and rounds < 8:
            alias = self.aliases[argv[0]]
            try:
                tokens = tokenize(alias)
            except ShellSyntaxError:
                break
            words = [token.word for token in tokens if token.kind == "word" and token.word]
            expanded: list[str] = []
            for word in words:
                expanded.extend(self.expand_word(word))
            argv = expanded + argv[1:]
            rounds += 1
        return argv

    def _absolute(self, path: str) -> str:
        return self.vfs.normalize(path, self.cwd)

    # ------------------------------------------------------------------ history
    def clear_history(self) -> None:
        self.history.clear()

    def history_search(self, prefix: str, limit: int = 10) -> list[str]:
        matches = [record.line for record in self.history if record.line.startswith(prefix)]
        return matches[-limit:]

    # --------------------------------------------------------------- completion
    def complete(self, text: str) -> list[str]:
        """Return completion candidates for the current input line."""
        if not text or text.endswith(" "):
            fragment = ""
            head = text
        else:
            head, _, fragment = text.rpartition(" ")
        words = head.split()
        if not words:
            return [f"{name} " for name in registry.names() if name.startswith(fragment)]

        if fragment.startswith("~"):
            prefix = self.home + fragment[1:]
            base, _, partial = prefix.rpartition("/")
            directory = base or "/"
        else:
            if fragment.startswith("/"):
                base, _, partial = fragment.rpartition("/")
                directory = base or "/"
            else:
                base = ""
                directory = self.cwd
                partial = fragment
        try:
            entries = self.vfs.listdir(directory)
        except VFSError:
            return []
        candidates = []
        for entry in entries:
            if entry.startswith(partial) and (partial.startswith(".") or not entry.startswith(".")):
                path = posixpath.join(directory, entry)
                if self.vfs.is_dir(path):
                    entry += "/"
                if fragment.startswith("~"):
                    entry = "~" + path[len(self.home):]
                    if not entry.endswith("/"):
                        entry = entry
                elif not fragment.startswith("/"):
                    entry = entry
                candidates.append(entry + (" " if not entry.endswith("/") else ""))
        return sorted(candidates)

    # --------------------------------------------------------------- snapshots
    def snapshot(self) -> dict[str, Any]:
        return {
            "vfs": self.vfs.snapshot(),
            "cwd": self.cwd,
            "env": dict(self.env),
            "aliases": dict(self.aliases),
            "sim_state": self.sim_state,
            "umask": self.umask_value,
        }

    @classmethod
    def restore(
        cls,
        data: Mapping[str, Any],
        *,
        system: Mapping[str, Any] | None = None,
        msg: Callable[..., str] | None = None,
        safety: SafetyScanner | None = None,
        reference: ReferenceData | None = None,
        use_real_man: bool = True,
        ai: Any | None = None,
    ) -> SandboxSession:
        session = cls(
            VFS.restore(dict(data.get("vfs", {}))),
            cwd=str(data.get("cwd", "/home/learner")),
            env=dict(data.get("env", {})),
            system=system,
            sim_state=dict(data.get("sim_state", {})),
            msg=msg,
            safety=safety,
            reference=reference,
            use_real_man=use_real_man,
            ai=ai,
        )
        session.aliases = dict(data.get("aliases", {}))
        session.umask_value = int(data.get("umask", 0o022))
        return session
