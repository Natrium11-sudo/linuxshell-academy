"""Tokenizer for the practice shell.

Supports single/double quotes, backslash escapes, comments, and the operators
``|``, ``&&``, ``||``, ``;``, ``>``, ``>>``, ``<``, ``2>``, ``2>>``, ``&>``.
Unsupported constructs (backticks, ``$((..))``, background jobs) are reported as
syntax errors by the parser instead of being executed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Longest operators first so ``>>`` wins over ``>``.
OPERATORS: tuple[str, ...] = (
    "&&",
    "||",
    "2>>",
    "2>",
    "&>>",
    "&>",
    ">>",
    "|",
    ";",
    ">",
    "<",
    "&",
)

WORD_BREAK = set(" \t\n|;&<>")

REDIRECT_OPS = {"2>", "2>>", "&>", "&>>", ">>", ">", "<"}


class ShellSyntaxError(Exception):
    """Syntax problem in the entered command line."""

    def __init__(self, key: str, **params: object) -> None:
        super().__init__(key)
        self.key = key
        self.params = params


@dataclass(frozen=True)
class Segment:
    """Part of a word, remembering quoting and whether variables expand."""

    text: str
    quoted: bool = False
    expand: bool = True


@dataclass(frozen=True)
class Word:
    """A shell word made of segments."""

    segments: tuple[Segment, ...] = ()

    @property
    def text(self) -> str:
        return "".join(segment.text for segment in self.segments)

    @property
    def quoted(self) -> bool:
        return any(segment.quoted for segment in self.segments)

    @property
    def has_glob(self) -> bool:
        return not self.quoted and any(char in self.text for char in "*?[")

    def __bool__(self) -> bool:
        return bool(self.segments)


@dataclass(frozen=True)
class Token:
    kind: str  # "word" | "op"
    word: Word | None = None
    op: str | None = None
    position: int = 0


@dataclass
class _Builder:
    segments: list[Segment] = field(default_factory=list)

    def add(self, text: str, quoted: bool, expand: bool = True) -> None:
        if not text:
            return
        if self.segments and self.segments[-1].quoted == quoted and self.segments[-1].expand == expand:
            last = self.segments.pop()
            self.segments.append(Segment(last.text + text, quoted, expand))
        else:
            self.segments.append(Segment(text, quoted, expand))

    def build(self) -> Word:
        return Word(tuple(self.segments))


def _match_operator(line: str, index: int) -> str | None:
    for op in OPERATORS:
        if line.startswith(op, index):
            return op
    return None


def tokenize(line: str) -> list[Token]:
    """Split a command line into tokens.

    Raises:
        ShellSyntaxError: on unterminated quotes or a trailing backslash.
    """
    tokens: list[Token] = []
    index = 0
    length = len(line)
    while index < length:
        char = line[index]
        if char in " \t\n":
            index += 1
            continue
        if char == "#":
            break  # comment until end of line (only at word start)
        operator = _match_operator(line, index)
        if operator is not None:
            tokens.append(Token("op", op=operator, position=index))
            index += len(operator)
            continue

        builder = _Builder()
        while index < length:
            char = line[index]
            if char in WORD_BREAK:
                break
            if char == "'":
                end = line.find("'", index + 1)
                if end == -1:
                    raise ShellSyntaxError("sandbox.syntax.unterminated_single_quote")
                builder.add(line[index + 1 : end], quoted=True, expand=False)
                index = end + 1
                continue
            if char == '"':
                index += 1
                chunk: list[str] = []
                while index < length and line[index] != '"':
                    if line[index] == "\\" and index + 1 < length and line[index + 1] in '"\\$`':
                        chunk.append(line[index + 1])
                        index += 2
                        continue
                    chunk.append(line[index])
                    index += 1
                if index >= length:
                    raise ShellSyntaxError("sandbox.syntax.unterminated_double_quote")
                index += 1  # closing quote
                builder.add("".join(chunk), quoted=True, expand=True)
                continue
            if char == "\\":
                if index + 1 >= length:
                    raise ShellSyntaxError("sandbox.syntax.trailing_backslash")
                builder.add(line[index + 1], quoted=True, expand=False)
                index += 2
                continue
            builder.add(char, quoted=False)
            index += 1
        word = builder.build()
        if word:
            tokens.append(Token("word", word=word, position=index))
    return tokens
