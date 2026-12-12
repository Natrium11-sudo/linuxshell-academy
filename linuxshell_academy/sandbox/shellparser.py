"""Parse a token list into pipelines of simple commands.

The parser is deliberately small: pipes, ``&&``/``||``/``;``, redirections and
plain words. Word expansion (variables, ``~``, globs) is delegated to a callable
provided by the session, so the parser itself stays free of VFS knowledge.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .lexer import REDIRECT_OPS, ShellSyntaxError, Word, tokenize

Expand = Callable[[Word], list[str]]


@dataclass
class Redirect:
    op: str
    target: str


@dataclass
class SimpleCommand:
    argv: list[str] = field(default_factory=list)
    redirects: list[Redirect] = field(default_factory=list)
    raw: str = ""

    def __bool__(self) -> bool:
        return bool(self.argv)


@dataclass
class Pipeline:
    commands: list[SimpleCommand] = field(default_factory=list)


@dataclass
class AndOr:
    pipelines: list[tuple[str | None, Pipeline]] = field(default_factory=list)


@dataclass
class CommandLine:
    jobs: list[AndOr] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.jobs)


class _State:
    def __init__(self) -> None:
        self.command = SimpleCommand()
        self.pipeline = Pipeline()
        self.job = AndOr()
        self.jobs: list[AndOr] = []
        self.pending_redirect: str | None = None
        self.pending_operator: str | None = None
        self.pipe_pending = False

    def finish_command(self) -> None:
        if self.pending_redirect is not None:
            raise ShellSyntaxError("sandbox.syntax.missing_redirect_target")
        if self.command.argv:
            self.command.raw = " ".join(self.command.argv)
            self.pipeline.commands.append(self.command)
        self.command = SimpleCommand()

    def finish_pipeline(self, operator: str | None = None) -> None:
        if self.pipe_pending:
            raise ShellSyntaxError("sandbox.syntax.empty_command")
        self.finish_command()
        if self.pipeline.commands:
            self.job.pipelines.append((self.pending_operator, self.pipeline))
            self.pipeline = Pipeline()
            self.pending_operator = operator

    def finish_job(self) -> None:
        self.finish_pipeline()
        if self.job.pipelines:
            self.jobs.append(self.job)
        self.job = AndOr()


def parse(line: str, expand: Expand) -> CommandLine:
    """Tokenize and parse ``line`` into a :class:`CommandLine`."""
    tokens = tokenize(line)
    if not tokens:
        return CommandLine()
    state = _State()

    for token in tokens:
        if token.kind == "word":
            assert token.word is not None
            values = expand(token.word)
            if state.pending_redirect is not None:
                if not values:
                    raise ShellSyntaxError("sandbox.syntax.missing_redirect_target")
                state.command.redirects.append(Redirect(state.pending_redirect, values[0]))
                state.pending_redirect = None
                continue
            state.command.argv.extend(values)
            state.pipe_pending = False
            continue

        op = token.op or ""
        if op in REDIRECT_OPS:
            if state.pending_redirect is not None:
                raise ShellSyntaxError("sandbox.syntax.missing_redirect_target")
            if op in {"&>", "&>>"}:
                # Represent "all output" as combined stdout redirection.
                state.pending_redirect = "&>" if op == "&>" else "&>>"
            else:
                state.pending_redirect = op
            continue
        if op == "|":
            if not state.command.argv:
                raise ShellSyntaxError("sandbox.syntax.empty_pipeline")
            state.finish_command()
            state.pipe_pending = True
            continue
        if op in {"&&", "||"}:
            if not state.command.argv and not state.pipeline.commands:
                raise ShellSyntaxError("sandbox.syntax.empty_command")
            state.finish_pipeline(op)
            continue
        if op == ";":
            state.finish_job()
            continue
        if op == "&":
            raise ShellSyntaxError("sandbox.syntax.background_not_supported")
        raise ShellSyntaxError("sandbox.syntax.unexpected_operator", op=op)

    state.finish_job()
    if not state.jobs:
        raise ShellSyntaxError("sandbox.syntax.empty_command")
    for job in state.jobs:
        for _operator, pipeline in job.pipelines:
            if not pipeline.commands:
                raise ShellSyntaxError("sandbox.syntax.empty_pipeline")
            if any(not command.argv for command in pipeline.commands):
                raise ShellSyntaxError("sandbox.syntax.empty_command")
    return CommandLine(state.jobs)
