"""Text processing: viewing, filtering, counting, sorting, editing streams."""

from __future__ import annotations

import difflib
import re

from ..vfs import VFSError, VFSNotFound
from .registry import CommandContext, CommandResult, command, flag, flag_value, split_options


def _read_inputs(session, operands: list[str], stdin: str) -> tuple[list[tuple[str, list[str]]], str | None]:
    """Read files (or stdin); return ``[(name, lines)]`` and an optional error."""
    if not operands:
        return [("-", stdin.splitlines())], None
    chunks: list[tuple[str, list[str]]] = []
    for operand in operands:
        path = session.vfs.normalize(operand, session.cwd)
        try:
            content = session.vfs.read(path)
        except VFSNotFound:
            return chunks, operand
        except VFSError:
            return chunks, operand
        chunks.append((operand, content.splitlines()))
    return chunks, None


@command("cat")
def cmd_cat(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    numbered = flag(flags, "n")
    chunks, error = _read_inputs(session, operands, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="cat", path=error)
    lines: list[str] = []
    for _, chunk in chunks:
        lines.extend(chunk)
    if numbered:
        width = len(str(len(lines)))
        lines = [f"{index:>{width}}  {line}" for index, line in enumerate(lines, start=1)]
    text = "\n".join(lines)
    if text and (ctx.stdin or operands):
        text += "\n"
    return CommandResult(stdout=text)


@command("less", "more")
def cmd_less(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if not ctx.args:
        return CommandResult(stdout=ctx.stdin)
    path = session.vfs.normalize(ctx.args[0], session.cwd)
    try:
        content = session.vfs.read(path)
    except VFSError:
        return ctx.fail("sandbox.errors.no_such_file", cmd=ctx.name, path=ctx.args[0])
    return CommandResult(stdout=content)


def _head_tail(ctx: CommandContext, tail: bool) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args, with_value="n")
    raw = flag_value(flags, "n", default="10")
    try:
        count = max(0, int(raw))
    except ValueError:
        return ctx.fail("sandbox.errors.invalid_option", cmd=ctx.name, option=raw)
    operands = [item for item in operands if not item.startswith("-")]
    chunks, error = _read_inputs(session, operands[:1], ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd=ctx.name, path=error)
    lines = chunks[0][1] if chunks else []
    selected = lines[-count:] if tail and count else lines[:count] if count else []
    text = "\n".join(selected)
    if text:
        text += "\n"
    return CommandResult(stdout=text)


@command("head")
def cmd_head(ctx: CommandContext) -> CommandResult:
    return _head_tail(ctx, tail=False)


@command("tail")
def cmd_tail(ctx: CommandContext) -> CommandResult:
    return _head_tail(ctx, tail=True)


@command("wc")
def cmd_wc(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    chunks, error = _read_inputs(session, operands, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="wc", path=error)
    lines_out: list[str] = []
    for name, chunk in chunks:
        chars = sum(len(line) + 1 for line in chunk) if chunk else len("".join(chunk))
        words = sum(len(line.split()) for line in chunk)
        if flag(flags, "l"):
            field = str(len(chunk))
        elif flag(flags, "w"):
            field = str(words)
        elif flag(flags, "c"):
            field = str(chars)
        else:
            field = f"{len(chunk):>7} {words:>7} {chars:>7}"
        lines_out.append(field if name == "-" else f"{field} {name}")
    return CommandResult(stdout="\n".join(lines_out))


@command("sort")
def cmd_sort(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    chunks, error = _read_inputs(session, operands, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="sort", path=error)
    lines = [line for _, chunk in chunks for line in chunk]
    if flag(flags, "n"):
        def numeric_key(value: str) -> tuple[int, float, str]:
            try:
                return (0, float(value.split()[0]), value)
            except (ValueError, IndexError):
                return (1, 0.0, value)

        lines.sort(key=numeric_key, reverse=flag(flags, "r"))
    else:
        lines.sort(reverse=flag(flags, "r"))
    if flag(flags, "u"):
        seen: list[str] = []
        for line in lines:
            if not seen or seen[-1] != line:
                seen.append(line)
        lines = seen
    return CommandResult(stdout="\n".join(lines) + ("\n" if lines else ""))


@command("uniq")
def cmd_uniq(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    chunks, error = _read_inputs(session, operands, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="uniq", path=error)
    lines = [line for _, chunk in chunks for line in chunk]
    result: list[str] = []
    previous: str | None = None
    count = 0
    for line in lines:
        if line == previous:
            count += 1
            continue
        if previous is not None:
            result.append(f"{count:>7} {previous}" if flag(flags, "c") else previous)
        previous, count = line, 1
    if previous is not None:
        result.append(f"{count:>7} {previous}" if flag(flags, "c") else previous)
    return CommandResult(stdout="\n".join(result) + ("\n" if result else ""))


@command("cut")
def cmd_cut(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args, with_value="df")
    delimiter = flag_value(flags, "d", default="\t") or "\t"
    field_spec = flag_value(flags, "f", default="")
    if not field_spec:
        return ctx.fail("sandbox.errors.missing_operand", cmd="cut")
    indices: set[int] = set()
    for part in field_spec.split(","):
        if "-" in part:
            start, _, end = part.partition("-")
            low = int(start) if start else 1
            high = int(end) if end else 99
            indices.update(range(low, high + 1))
        elif part.isdigit():
            indices.add(int(part))
    chunks, error = _read_inputs(session, operands, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="cut", path=error)
    output: list[str] = []
    for _, chunk in chunks:
        for line in chunk:
            fields = line.split(delimiter)
            output.append(delimiter.join(
                fields[index - 1] for index in sorted(indices) if 0 < index <= len(fields)
            ))
    return CommandResult(stdout="\n".join(output) + ("\n" if output else ""))


@command("grep")
def cmd_grep(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args, with_value="e")
    if not operands:
        return ctx.fail("sandbox.errors.missing_operand", cmd="grep")
    pattern = operands[0]
    files = operands[1:]
    regex_flags = re.IGNORECASE if flag(flags, "i") else 0
    try:
        regex = re.compile(pattern, regex_flags)
    except re.error:
        return CommandResult(stderr=f"grep: invalid regular expression: {pattern}", exit_code=2)
    chunks, error = _read_inputs(session, files, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="grep", path=error)
    invert = flag(flags, "v")
    show_numbers = flag(flags, "n")
    count_only = flag(flags, "c")
    matches = 0
    output: list[str] = []
    show_name = len(files) > 1
    for name, chunk in chunks:
        for number, line in enumerate(chunk, start=1):
            hit = bool(regex.search(line))
            if hit == invert:
                continue
            matches += 1
            if count_only:
                continue
            prefix = f"{name}:" if show_name else ""
            if show_numbers:
                prefix += f"{number}:"
            output.append(f"{prefix}{line}")
    if count_only:
        return CommandResult(stdout=str(matches))
    return CommandResult(stdout="\n".join(output), exit_code=0 if matches else 1)


@command("sed")
def cmd_sed(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    args = list(ctx.args)
    if not args:
        return ctx.fail("sandbox.errors.missing_operand", cmd="sed")
    script = args.pop(0)
    expression = re.fullmatch(r"s(.)(.*?)\1(.*?)\1([gi]*)", script)
    if not expression:
        return CommandResult(
            stderr="sed: this practice environment only supports s/old/new/[gi] substitutions",
            exit_code=1,
        )
    delimiter, old, new, modifiers = expression.groups()
    chunks, error = _read_inputs(session, args, ctx.stdin)
    if error:
        return ctx.fail("sandbox.errors.no_such_file", cmd="sed", path=error)
    try:
        regex = re.compile(old, re.IGNORECASE if "i" in modifiers else 0)
    except re.error:
        return CommandResult(stderr=f"sed: invalid regular expression: {old}", exit_code=2)
    output: list[str] = []
    for _, chunk in chunks:
        for line in chunk:
            output.append(regex.sub(new, line, count=0 if "g" in modifiers else 1))
    return CommandResult(stdout="\n".join(output) + ("\n" if output else ""))


@command("echo")
def cmd_echo(ctx: CommandContext) -> CommandResult:
    args = list(ctx.args)
    newline = True
    interpret = False
    while args and args[0] in {"-n", "-e", "-ne", "-en"}:
        option = args.pop(0)
        if "n" in option:
            newline = False
        if "e" in option:
            interpret = True
    text = " ".join(args)
    if interpret:
        text = text.encode("utf-8").decode("unicode_escape")
    return CommandResult(stdout=text + ("\n" if newline else ""))


@command("tee")
def cmd_tee(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    _, flags, operands = split_options(ctx.args)
    if not operands:
        return ctx.fail("sandbox.errors.missing_operand", cmd="tee")
    for operand in operands:
        try:
            session.vfs.write(session.vfs.normalize(operand, session.cwd), ctx.stdin, append=flag(flags, "a"))
        except VFSError:
            return ctx.fail("sandbox.errors.permission_denied", cmd="tee", path=operand)
    return CommandResult(stdout=ctx.stdin)


@command("diff")
def cmd_diff(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    if len(ctx.args) != 2:
        return ctx.fail("sandbox.errors.missing_operand", cmd="diff")
    try:
        left = session.vfs.read(session.vfs.normalize(ctx.args[0], session.cwd)).splitlines(keepends=True)
        right = session.vfs.read(session.vfs.normalize(ctx.args[1], session.cwd)).splitlines(keepends=True)
    except VFSError:
        return ctx.fail("sandbox.errors.no_such_file", cmd="diff", path=ctx.args[0])
    diff = list(difflib.unified_diff(left, right, fromfile=ctx.args[0], tofile=ctx.args[1]))
    return CommandResult(stdout="".join(diff), exit_code=0 if not diff else 1)
