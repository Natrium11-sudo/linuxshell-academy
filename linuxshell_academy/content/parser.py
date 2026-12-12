"""Parse YAML into the content models, with precise error messages."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml

from ..i18n.localized import LocalizationError, LocalizedList, LocalizedText
from .models import (
    CheckSpec,
    CommandEntry,
    EnvironmentSpec,
    Example,
    Lesson,
    Link,
    Module,
    QuizOption,
    QuizQuestion,
    Solution,
    Task,
    TheorySection,
)


class ContentError(ValueError):
    """A content file is missing a field or has the wrong shape."""

    def __init__(self, source: str | Path, message: str) -> None:
        self.source = str(source)
        self.message = message
        super().__init__(f"{self.source}: {message}")


def _mapping(raw: Any, where: str, source: str) -> Mapping[str, Any]:
    if not isinstance(raw, Mapping):
        raise ContentError(source, f"{where} must be a mapping")
    return raw


def _list(raw: Any, where: str, source: str) -> list[Any]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ContentError(source, f"{where} must be a list")
    return raw


def _text(raw: Any, where: str, source: str, *, required: bool = True) -> LocalizedText | None:
    if raw is None:
        if required:
            raise ContentError(source, f"{where} is required")
        return None
    try:
        return LocalizedText.parse(raw, where=where)
    except LocalizationError as exc:
        raise ContentError(source, str(exc)) from exc


def _text_list(raw: Any, where: str, source: str, *, required: bool = True) -> LocalizedList | None:
    if raw is None:
        if required:
            raise ContentError(source, f"{where} is required")
        return None
    try:
        return LocalizedList.parse(raw, where=where)
    except LocalizationError as exc:
        raise ContentError(source, str(exc)) from exc


def _strings(raw: Any, where: str, source: str, *, preserve: bool = False) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ContentError(source, f"{where} must be a list")
    values = []
    for item in raw:
        if not isinstance(item, str):
            raise ContentError(source, f"{where} must contain strings")
        values.append(item if preserve else item.strip())
    return tuple(values)


def _load_yaml(path: Path) -> Mapping[str, Any]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ContentError(path, f"cannot read file: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ContentError(path, f"invalid YAML: {exc}") from exc
    if raw is None:
        raise ContentError(path, "file is empty")
    return _mapping(raw, "document", str(path))


def _parse_environment(raw: Any, source: str) -> EnvironmentSpec:
    data = _mapping(raw, "environment", source)
    base = data.get("base")
    if not isinstance(base, str) or not base:
        raise ContentError(source, "environment.base is required")
    entries = _list(data.get("entries"), "environment.entries", source)
    return EnvironmentSpec(
        base=base,
        cwd=str(data["cwd"]) if data.get("cwd") else None,
        entries=tuple(_mapping(entry, "environment.entries[]", source) for entry in entries),
        pacman=_mapping(data["pacman"], "environment.pacman", source) if data.get("pacman") else None,
        packages=_mapping(data["packages"], "environment.packages", source) if data.get("packages") else None,
    )


def _parse_examples(raw: Iterable[Any], where: str, source: str) -> tuple[Example, ...]:
    examples = []
    for index, item in enumerate(raw):
        entry = _mapping(item, f"{where}[{index}]", source)
        command = entry.get("command")
        if not isinstance(command, str) or not command:
            raise ContentError(source, f"{where}[{index}].command is required")
        examples.append(
            Example(
                command=command,
                explanation=_text(entry.get("explanation"), f"{where}[{index}].explanation", source),  # type: ignore[arg-type]
                output=str(entry["output"]) if entry.get("output") is not None else None,
            )
        )
    return tuple(examples)


def _parse_links(raw: Iterable[Any], where: str, source: str) -> tuple[Link, ...]:
    links = []
    for index, item in enumerate(raw):
        entry = _mapping(item, f"{where}[{index}]", source)
        url = entry.get("url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise ContentError(source, f"{where}[{index}].url must be an http(s) URL")
        links.append(
            Link(
                title=_text(entry.get("title"), f"{where}[{index}].title", source),  # type: ignore[arg-type]
                url=url,
            )
        )
    return tuple(links)


def _parse_check(raw: Any, where: str, source: str) -> CheckSpec:
    entry = _mapping(raw, where, source)
    kind = entry.get("type")
    if not isinstance(kind, str) or not kind:
        raise ContentError(source, f"{where}.type is required")
    return CheckSpec(
        type=kind,
        params=dict(entry),
        fail_hint=_text(entry.get("fail_hint"), f"{where}.fail_hint", source, required=False),  # type: ignore[arg-type]
    )


def _parse_task(raw: Any, index: int, source: str) -> Task:
    where = f"tasks[{index}]"
    entry = _mapping(raw, where, source)
    task_id = entry.get("id")
    if not isinstance(task_id, str) or not task_id:
        raise ContentError(source, f"{where}.id is required")
    solution = _mapping(entry.get("solution") or {}, f"{where}.solution", source)
    commands = _strings(solution.get("commands"), f"{where}.solution.commands", source)
    if not commands:
        raise ContentError(source, f"{where}.solution.commands must not be empty")
    raw_checks = entry.get("checks")
    if raw_checks is None and entry.get("check") is not None:
        raw_checks = [entry["check"]]
    checks = tuple(
        _parse_check(item, f"{where}.checks[{position}]", source)
        for position, item in enumerate(_list(raw_checks, f"{where}.checks", source))
    )
    if not checks:
        raise ContentError(source, f"{where}.checks must not be empty")
    return Task(
        id=task_id,
        text=_text(entry.get("text"), f"{where}.text", source),  # type: ignore[arg-type]
        hint=_text(entry.get("hint"), f"{where}.hint", source, required=False),  # type: ignore[arg-type]
        solution=Solution(
            commands=commands,
            explanation=_text(
                solution.get("explanation"), f"{where}.solution.explanation", source, required=False
            ),  # type: ignore[arg-type]
        ),
        checks=checks,
    )


def _parse_quiz(raw: Iterable[Any], where: str, source: str) -> tuple[QuizQuestion, ...]:
    questions = []
    for index, item in enumerate(raw):
        entry = _mapping(item, f"{where}[{index}]", source)
        options = []
        for option_index, option in enumerate(_list(entry.get("options"), f"{where}[{index}].options", source)):
            option_data = _mapping(option, f"{where}[{index}].options[{option_index}]", source)
            options.append(
                QuizOption(
                    text=_text(option_data.get("text"), f"{where}[{index}].options[{option_index}].text", source),  # type: ignore[arg-type]
                    correct=bool(option_data.get("correct", False)),
                )
            )
        if not options:
            raise ContentError(source, f"{where}[{index}].options must not be empty")
        questions.append(
            QuizQuestion(
                id=str(entry.get("id") or f"quiz_{index + 1}"),
                question=_text(entry.get("question"), f"{where}[{index}].question", source),  # type: ignore[arg-type]
                options=tuple(options),
                explanation=_text(
                    entry.get("explanation"), f"{where}[{index}].explanation", source, required=False
                ),  # type: ignore[arg-type]
            )
        )
    return tuple(questions)


def load_lesson(path: Path) -> Lesson:
    """Parse one lesson file."""
    source = str(path)
    raw = _load_yaml(path)
    for key in ("id", "module", "level", "title", "summary", "goals", "theory", "examples", "environment", "tasks"):
        if key not in raw:
            raise ContentError(source, f"required field '{key}' is missing")
    level = str(raw["level"])
    if level not in {"beginner", "intermediate", "advanced"}:
        raise ContentError(source, f"level must be beginner, intermediate or advanced (got {level!r})")
    theory = []
    for index, item in enumerate(_list(raw.get("theory"), "theory", source)):
        entry = _mapping(item, f"theory[{index}]", source)
        theory.append(
            TheorySection(
                heading=_text(entry.get("heading"), f"theory[{index}].heading", source, required=False),  # type: ignore[arg-type]
                body=_text(entry.get("body"), f"theory[{index}].body", source),  # type: ignore[arg-type]
            )
        )
    return Lesson(
        id=str(raw["id"]),
        module=str(raw["module"]),
        order=int(raw.get("order", 0)),
        level=level,
        estimated_minutes=int(raw.get("estimated_minutes", 10)),
        prerequisites=_strings(raw.get("prerequisites"), "prerequisites", source),
        tags=_strings(raw.get("tags"), "tags", source),
        systems=_strings(raw.get("systems"), "systems", source),
        title=_text(raw["title"], "title", source),  # type: ignore[arg-type]
        summary=_text(raw["summary"], "summary", source),  # type: ignore[arg-type]
        goals=_text_list(raw["goals"], "goals", source),  # type: ignore[arg-type]
        theory=tuple(theory),
        examples=_parse_examples(_list(raw.get("examples"), "examples", source), "examples", source),
        common_mistakes=_text_list(raw.get("common_mistakes"), "common_mistakes", source, required=False),  # type: ignore[arg-type]
        simulation_note=_text(raw.get("simulation_note"), "simulation_note", source, required=False),  # type: ignore[arg-type]
        environment=_parse_environment(raw["environment"], source),
        tasks=tuple(_parse_task(item, index, source) for index, item in enumerate(_list(raw["tasks"], "tasks", source))),
        quiz=_parse_quiz(_list(raw.get("quiz"), "quiz", source), "quiz", source),
        related_commands=_strings(raw.get("related_commands"), "related_commands", source),
        archwiki=_parse_links(_list(raw.get("archwiki"), "archwiki", source), "archwiki", source),
        source=source,
        schema_version=int(raw.get("schema_version", 1)),
    )


def load_command(path: Path) -> CommandEntry:
    """Parse one command reference file."""
    source = str(path)
    raw = _load_yaml(path)
    for key in ("name", "short", "description", "syntax"):
        if key not in raw:
            raise ContentError(source, f"required field '{key}' is missing")
    options = []
    for index, item in enumerate(_list(raw.get("options"), "options", source)):
        entry = _mapping(item, f"options[{index}]", source)
        flag_text = entry.get("flag")
        if not isinstance(flag_text, str) or not flag_text:
            raise ContentError(source, f"options[{index}].flag is required")
        description = _text(entry.get("description"), f"options[{index}].description", source)
        assert description is not None  # required=True above
        options.append((flag_text, description))
    return CommandEntry(
        name=str(raw["name"]),
        short=_text(raw["short"], "short", source),  # type: ignore[arg-type]
        description=_text(raw["description"], "description", source),  # type: ignore[arg-type]
        syntax=str(raw["syntax"]),
        options=tuple(options),
        examples=_parse_examples(_list(raw.get("examples"), "examples", source), "examples", source),
        mistakes=_text_list(raw.get("mistakes"), "mistakes", source, required=False),  # type: ignore[arg-type]
        risk=_text(raw.get("risk"), "risk", source, required=False),  # type: ignore[arg-type]
        when=_text(raw.get("when"), "when", source, required=False),  # type: ignore[arg-type]
        related=_strings(raw.get("related"), "related", source),
        man=str(raw.get("man", raw["name"])),
        archwiki=str(raw.get("archwiki", "")),
        source=source,
    )


def load_modules(path: Path) -> dict[str, Module]:
    """Parse ``data/modules.yaml``."""
    source = str(path)
    raw = _load_yaml(path)
    modules: dict[str, Module] = {}
    for index, item in enumerate(_list(raw.get("modules"), "modules", source)):
        entry = _mapping(item, f"modules[{index}]", source)
        module_id = entry.get("id")
        if not isinstance(module_id, str) or not module_id:
            raise ContentError(source, f"modules[{index}].id is required")
        modules[module_id] = Module(
            id=module_id,
            order=int(entry.get("order", index)),
            title=_text(entry.get("title"), f"modules[{index}].title", source),  # type: ignore[arg-type]
            description=_text(
                entry.get("description"), f"modules[{index}].description", source, required=False
            ),  # type: ignore[arg-type]
        )
    return modules
