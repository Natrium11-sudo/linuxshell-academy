"""Validation for lessons, commands and translations.

The repository already rejects malformed YAML; this module additionally checks
semantics that a parser cannot know: known check types, absolute paths, valid
modes, exactly one correct quiz option, references to existing commands, and
complete English/German content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import LOCALES, SYSTEMS
from ..i18n.loader import load_all, missing_keys
from ..i18n.localized import LocalizedList, LocalizedText
from .models import CheckSpec, CommandEntry, Lesson
from .repository import ContentRepository


@dataclass(frozen=True)
class Issue:
    source: str
    message: str
    severity: str = "error"

    def __str__(self) -> str:
        return f"[{self.severity}] {self.source}: {self.message}"


def _check_types() -> frozenset[str]:
    from ..checker.checks import CHECK_TYPES

    return frozenset(CHECK_TYPES)


def _implemented_commands() -> set[str]:
    """Every command the practice shell actually implements."""
    from ..sandbox.commands import (  # noqa: F401  (registration side effects)
        filesystem,
        package_sim,
        pacman_sim,
        permissions,
        registry,
        system,
        text,
        tooling,
    )

    return set(registry.names())


def _localized_text_issues(value: LocalizedText | None, where: str, source: str) -> list[Issue]:
    issues: list[Issue] = []
    if value is None:
        return issues
    for locale in LOCALES:
        if not value.get(locale):
            issues.append(Issue(source, f"{where} has no '{locale}' text"))
    return issues


def _localized_list_issues(value: LocalizedList | None, where: str, source: str) -> list[Issue]:
    issues: list[Issue] = []
    if value is None:
        return issues
    lengths = {locale: len(value.get(locale)) for locale in LOCALES}
    for locale in LOCALES:
        if not lengths[locale]:
            issues.append(Issue(source, f"{where} has no '{locale}' entries"))
    if len(set(lengths.values())) > 1:
        issues.append(Issue(source, f"{where} differs in length between languages: {lengths}"))
    return issues


def validate_check(check: CheckSpec, where: str, source: str) -> list[Issue]:
    issues: list[Issue] = []
    known = _check_types()
    if check.type not in known:
        issues.append(Issue(source, f"{where}: unknown check type '{check.type}'"))
        return issues
    if check.type in {"path_exists", "path_absent", "permissions_are", "file_contents", "listing_equals", "current_directory_is"}:
        path = check.get("path")
        if not isinstance(path, str) or not path.startswith("/"):
            issues.append(Issue(source, f"{where}: 'path' must be absolute"))
    if check.type == "permissions_are":
        mode = check.get("mode")
        try:
            if mode is None or not re.fullmatch(r"0?[0-7]{3}", str(mode)):
                raise ValueError
        except ValueError:
            issues.append(Issue(source, f"{where}: invalid mode {mode!r}"))
    if check.type == "command_executed" and not check.get("argv"):
        issues.append(Issue(source, f"{where}: 'argv' is required"))
    if check.type == "output_matches":
        pattern = check.get("pattern")
        if not pattern:
            issues.append(Issue(source, f"{where}: 'pattern' is required"))
        else:
            try:
                re.compile(str(pattern))
            except re.error as exc:
                issues.append(Issue(source, f"{where}: invalid regex: {exc}"))
    if check.type == "sim_state" and not check.get("package"):
        issues.append(Issue(source, f"{where}: 'package' is required for sim_state"))
    return issues


def validate_lesson(lesson: Lesson, known_commands: set[str], known_ids: set[str]) -> list[Issue]:
    source = lesson.source or lesson.id
    issues: list[Issue] = []
    if lesson.level not in {"beginner", "intermediate", "advanced"}:
        issues.append(Issue(source, f"invalid level '{lesson.level}'"))
    if not re.fullmatch(r"[a-z0-9_]+", lesson.id):
        issues.append(Issue(source, f"invalid lesson id '{lesson.id}'"))
    for system in lesson.systems:
        if system not in SYSTEMS:
            issues.append(
                Issue(source, f"unknown system '{system}' (allowed: {', '.join(SYSTEMS)})")
            )
    if lesson.schema_version != 1:
        issues.append(Issue(source, f"unsupported schema_version {lesson.schema_version}"))
    if not lesson.tasks:
        issues.append(Issue(source, "lesson has no tasks"))
    for field_name, value in (
        ("title", lesson.title),
        ("summary", lesson.summary),
        ("simulation_note", lesson.simulation_note),
    ):
        issues.extend(_localized_text_issues(value, field_name, source))
    issues.extend(_localized_list_issues(lesson.goals, "goals", source))
    issues.extend(_localized_list_issues(lesson.common_mistakes, "common_mistakes", source))
    for index, section in enumerate(lesson.theory):
        issues.extend(_localized_text_issues(section.body, f"theory[{index}].body", source))
        issues.extend(_localized_text_issues(section.heading, f"theory[{index}].heading", source))
    for index, example in enumerate(lesson.examples):
        issues.extend(_localized_text_issues(example.explanation, f"examples[{index}].explanation", source))
    for prerequisite in lesson.prerequisites:
        if prerequisite not in known_ids:
            issues.append(Issue(source, f"unknown prerequisite '{prerequisite}'"))
    implemented = _implemented_commands()
    for name in lesson.related_commands:
        if name not in known_commands and name not in implemented:
            issues.append(Issue(source, f"related command '{name}' is neither in the reference nor implemented"))
    for task in lesson.tasks:
        issues.extend(_localized_text_issues(task.text, f"tasks.{task.id}.text", source))
        issues.extend(_localized_text_issues(task.hint, f"tasks.{task.id}.hint", source))
        if not task.solution.commands:
            issues.append(Issue(source, f"tasks.{task.id}: empty solution"))
        for index, check in enumerate(task.checks):
            issues.extend(validate_check(check, f"tasks.{task.id}.checks[{index}]", source))
    for question in lesson.quiz:
        correct = sum(1 for option in question.options if option.correct)
        if correct != 1:
            issues.append(Issue(source, f"quiz.{question.id}: exactly one correct option required, found {correct}"))
        for option in question.options:
            issues.extend(_localized_text_issues(option.text, f"quiz.{question.id}.option", source))
    return issues


def validate_task_solutions(lesson: Lesson, data_dir: Path, reference: Any) -> list[Issue]:
    """Execute every task solution and verify that its checks really pass.

    This catches checks that point at a mistyped path, solutions that miss a
    step, and state assumptions that stopped holding after a content edit. It is
    the same contract the test suite enforces, but available when adding content
    through ``linuxshell-academy --validate``.
    """
    from ..checker.engine import check_task
    from ..sandbox.fixtures import build_vfs, load_fixture, merge_environment, sim_state_from
    from ..sandbox.safety import SafetyScanner
    from ..sandbox.session import SandboxSession

    source = lesson.source or lesson.id
    try:
        fixture = load_fixture(data_dir, lesson.environment.base)
        merged = merge_environment(
            fixture,
            cwd=lesson.environment.cwd,
            entries=list(lesson.environment.entries),
            pacman=lesson.environment.pacman,
            packages=lesson.environment.packages,
        )
        vfs = build_vfs(merged)
    except Exception as exc:  # noqa: BLE001 - report the problem instead of aborting validation
        return [Issue(source, f"cannot build the practice environment: {exc}")]

    session = SandboxSession(
        vfs,
        cwd=merged.cwd,
        system=merged.system,
        sim_state=sim_state_from(merged),
        safety=SafetyScanner.from_data(data_dir),
        reference=reference,
        use_real_man=False,
    )
    issues: list[Issue] = []
    for task in lesson.tasks:
        for command in task.solution.commands:
            session.run(command)
        outcome = check_task(task, session)
        for failure in outcome.failed:
            issues.append(
                Issue(
                    source,
                    f"tasks.{task.id}: the solution does not satisfy "
                    f"{failure.check} ({failure.reason})",
                )
            )
    return issues


def validate_command(entry: CommandEntry, known: set[str]) -> list[Issue]:
    source = entry.source or entry.name
    issues: list[Issue] = []
    issues.extend(_localized_text_issues(entry.short, "short", source))
    issues.extend(_localized_text_issues(entry.description, "description", source))
    issues.extend(_localized_text_issues(entry.risk, "risk", source))
    issues.extend(_localized_text_issues(entry.when, "when", source))
    issues.extend(_localized_list_issues(entry.mistakes, "mistakes", source))
    for index, (_flag, description) in enumerate(entry.options):
        issues.extend(_localized_text_issues(description, f"options[{index}]", source))
    for index, example in enumerate(entry.examples):
        issues.extend(_localized_text_issues(example.explanation, f"examples[{index}]", source))
    implemented = _implemented_commands()
    for related in entry.related:
        if related not in known and related not in implemented:
            issues.append(
                Issue(source, f"related command '{related}' is not in the reference", severity="warning")
            )
    return issues


def validate_content(data_dir: Path) -> list[Issue]:
    """Validate every lesson, command and translation bundle."""
    repository = ContentRepository(data_dir)
    issues: list[Issue] = [Issue("data", message) for message in repository.errors]
    lessons = repository.lessons
    known_ids = {lesson.id for lesson in lessons}
    known_commands = set(repository.commands)
    reference = repository.reference_data()
    for lesson in lessons:
        issues.extend(validate_lesson(lesson, known_commands, known_ids))
        issues.extend(validate_task_solutions(lesson, data_dir, reference))
    for entry in repository.commands.values():
        issues.extend(validate_command(entry, known_commands))
    english = load_all(data_dir, "en")
    for locale in LOCALES:
        if locale == "en":
            continue
        other = load_all(data_dir, locale)
        for key in missing_keys(english, other):
            issues.append(Issue(f"translations/{locale}", f"missing key '{key}'"))
        for key in missing_keys(other, english):
            issues.append(Issue(f"translations/{locale}", f"unknown key '{key}'"))
    return sorted(issues, key=lambda item: (item.source, item.message))
