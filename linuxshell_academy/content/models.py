"""Typed models for lessons and command reference entries."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ..i18n.localized import LocalizedList, LocalizedText

LEVELS = ("beginner", "intermediate", "advanced")


@dataclass(frozen=True)
class TheorySection:
    heading: LocalizedText | None
    body: LocalizedText


@dataclass(frozen=True)
class Example:
    command: str
    explanation: LocalizedText
    output: str | None = None


@dataclass(frozen=True)
class CheckSpec:
    """One condition that must hold after the learner's commands."""

    type: str
    params: Mapping[str, Any]
    fail_hint: LocalizedText | None = None

    def get(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)


@dataclass(frozen=True)
class Solution:
    commands: tuple[str, ...]
    explanation: LocalizedText | None = None


@dataclass(frozen=True)
class Task:
    id: str
    text: LocalizedText
    solution: Solution
    checks: tuple[CheckSpec, ...]
    hint: LocalizedText | None = None


@dataclass(frozen=True)
class QuizOption:
    text: LocalizedText
    correct: bool = False


@dataclass(frozen=True)
class QuizQuestion:
    id: str
    question: LocalizedText
    options: tuple[QuizOption, ...]
    explanation: LocalizedText | None = None


@dataclass(frozen=True)
class Link:
    title: LocalizedText
    url: str


@dataclass(frozen=True)
class EnvironmentSpec:
    """Declarative description of the lesson's practice environment."""

    base: str
    cwd: str | None = None
    entries: tuple[Mapping[str, Any], ...] = ()
    pacman: Mapping[str, Any] | None = None
    packages: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class Lesson:
    id: str
    module: str
    order: int
    level: str
    estimated_minutes: int
    title: LocalizedText
    summary: LocalizedText
    goals: LocalizedList
    theory: tuple[TheorySection, ...]
    examples: tuple[Example, ...]
    environment: EnvironmentSpec
    tasks: tuple[Task, ...]
    prerequisites: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    #: Distributions this lesson is written for. Empty means every system.
    systems: tuple[str, ...] = ()
    common_mistakes: LocalizedList | None = None
    simulation_note: LocalizedText | None = None
    quiz: tuple[QuizQuestion, ...] = ()
    related_commands: tuple[str, ...] = ()
    archwiki: tuple[Link, ...] = ()
    source: str = ""
    schema_version: int = 1

    def for_system(self, system: str) -> bool:
        """True when the lesson applies to ``system``."""
        return not self.systems or system in self.systems

    @property
    def task_ids(self) -> tuple[str, ...]:
        return tuple(task.id for task in self.tasks)

    def task(self, task_id: str) -> Task | None:
        return next((task for task in self.tasks if task.id == task_id), None)


@dataclass(frozen=True)
class CommandEntry:
    """One entry of the command reference."""

    name: str
    short: LocalizedText
    description: LocalizedText
    syntax: str
    options: tuple[tuple[str, LocalizedText], ...] = ()
    examples: tuple[Example, ...] = ()
    mistakes: LocalizedList | None = None
    risk: LocalizedText | None = None
    when: LocalizedText | None = None
    related: tuple[str, ...] = ()
    man: str = ""
    archwiki: str = ""
    source: str = ""

    def manual_text(self, locale: str) -> str:
        """Render a compact man-page-like text for ``man <name>``."""
        title = f"{self.name.upper()}(1)"
        lines = [
            f"{title:<28}User Commands{title:>28}",
            "",
            "NAME",
            f"       {self.name} - {self.short.get(locale)}",
            "",
            "SYNOPSIS",
            f"       {self.syntax}",
            "",
            "DESCRIPTION",
            *[f"       {line}" for line in self.description.get(locale).splitlines()],
        ]
        if self.options:
            lines += ["", "OPTIONS"]
            for flag_text, description in self.options:
                lines.append(f"       {flag_text}")
                lines += [f"              {line}" for line in description.get(locale).splitlines()]
        if self.examples:
            lines += ["", "EXAMPLES"]
            for example in self.examples:
                lines.append(f"       $ {example.command}")
                lines += [f"              {line}" for line in example.explanation.get(locale).splitlines()]
        if self.when:
            lines += ["", "WHEN TO USE IT"]
            lines += [f"       {line}" for line in self.when.get(locale).splitlines()]
        if self.risk:
            lines += ["", "RISKS", *[f"       {line}" for line in self.risk.get(locale).splitlines()]]
        if self.related:
            lines += ["", "SEE ALSO", f"       {', '.join(self.related)}"]
        lines += ["", f"       Full manual on your system: man {self.man or self.name}"]
        if self.archwiki:
            lines += [f"       ArchWiki: {self.archwiki}"]
        lines.append("")
        return "\n".join(lines)


@dataclass(frozen=True)
class Module:
    id: str
    order: int
    title: LocalizedText
    description: LocalizedText | None = None


@dataclass
class ContentIndex:
    """Everything loaded from ``data/``."""

    lessons: tuple[Lesson, ...] = ()
    commands: Mapping[str, CommandEntry] = field(default_factory=dict)
    modules: Mapping[str, Module] = field(default_factory=dict)
