"""Content tests: parsing, validation, translation parity, lesson solutions."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from linuxshell_academy.content.models import Lesson
from linuxshell_academy.content.parser import ContentError, load_lesson
from linuxshell_academy.content.repository import ContentRepository
from linuxshell_academy.content.validator import validate_check, validate_content
from tests.conftest import run_solutions


def test_repository_loads_without_errors(repository: ContentRepository) -> None:
    assert repository.errors == []
    assert len(repository.lessons) >= 10
    assert len(repository.commands) >= 20


def test_content_is_valid(data_dir: Path) -> None:
    issues = [issue for issue in validate_content(data_dir) if issue.severity == "error"]
    assert issues == [], "\n".join(str(issue) for issue in issues)


def test_lesson_ids_are_unique(repository: ContentRepository) -> None:
    ids = [lesson.id for lesson in repository.lessons]
    assert len(ids) == len(set(ids))


def test_every_lesson_has_both_languages(repository: ContentRepository) -> None:
    for lesson in repository.lessons:
        for locale in ("en", "de"):
            assert lesson.title.get(locale), f"{lesson.id}: title.{locale}"
            assert lesson.summary.get(locale), f"{lesson.id}: summary.{locale}"
            assert lesson.goals.get(locale), f"{lesson.id}: goals.{locale}"
            for task in lesson.tasks:
                assert task.text.get(locale), f"{lesson.id}/{task.id}: text.{locale}"
            for section in lesson.theory:
                assert section.body.get(locale), f"{lesson.id}: theory body.{locale}"


def test_related_commands_exist(repository: ContentRepository) -> None:
    from linuxshell_academy.content.validator import _implemented_commands

    known = set(repository.commands) | _implemented_commands()
    for lesson in repository.lessons:
        for name in lesson.related_commands:
            assert name in known, f"{lesson.id} references unknown command {name}"


def test_every_lesson_solution_satisfies_its_checks(repository: ContentRepository, data_dir: Path, session_factory) -> None:
    failures: list[str] = []
    for lesson in repository.lessons:
        session = session_factory(lesson)
        failures.extend(run_solutions(lesson, session))
    assert failures == [], "\n".join(failures)


def test_lessons_also_work_in_german(repository: ContentRepository, session_factory) -> None:
    """German UI must not change the outcome of any state check."""
    failures: list[str] = []
    for lesson in repository.lessons:
        session = session_factory(lesson, locale="de")
        failures.extend(run_solutions(lesson, session))
    assert failures == [], "\n".join(failures)


def test_parser_reports_missing_fields(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("id: broken\n", encoding="utf-8")
    with pytest.raises(ContentError) as excinfo:
        load_lesson(path)
    assert "required field" in str(excinfo.value)


def test_parser_rejects_unknown_level(tmp_path: Path, data_dir: Path) -> None:
    source = (data_dir / "lessons" / "02_filesystem" / "01_navigation.yaml").read_text(encoding="utf-8")
    path = tmp_path / "lesson.yaml"
    path.write_text(source.replace("level: beginner", "level: wizard"), encoding="utf-8")
    with pytest.raises(ContentError):
        load_lesson(path)


def test_lessons_are_sorted_by_module_and_order(repository: ContentRepository) -> None:
    lessons = repository.lessons
    assert lessons[0].id == "basics_01"
    assert lessons[-1].module.startswith("09")
    modules = [lesson.module for lesson in lessons]
    assert modules == sorted(modules)


def test_task_ids_are_unique_per_lesson(repository: ContentRepository) -> None:
    for lesson in repository.lessons:
        ids = [task.id for task in lesson.tasks]
        assert len(ids) == len(set(ids)), lesson.id


def test_lesson_type_is_lesson(repository: ContentRepository) -> None:
    assert all(isinstance(lesson, Lesson) for lesson in repository.lessons)


def test_lessons_can_be_limited_to_a_distribution(repository: ContentRepository) -> None:
    package_lessons = {
        system: {lesson.id for lesson in repository.lessons_for(system) if lesson.module == "07_pacman"}
        for system in ("arch", "fedora", "ubuntu")
    }
    assert package_lessons == {"arch": {"pacman_01"}, "fedora": {"dnf_01"}, "ubuntu": {"apt_01"}}
    for system, ids in package_lessons.items():
        assert ids, f"{system} has no package management lesson"


def test_neutral_lessons_are_shown_for_every_distribution(repository: ContentRepository) -> None:
    for system in ("arch", "fedora", "ubuntu"):
        visible = {lesson.id for lesson in repository.lessons_for(system)}
        assert "basics_01" in visible
        assert "safety_01" in visible
        assert len(visible) == len(repository.lessons) - 2


def test_lessons_default_to_every_distribution(repository: ContentRepository) -> None:
    assert repository.lesson("basics_01").systems == ()
    assert repository.lesson("pacman_01").systems == ("arch",)
    assert repository.lesson("dnf_01").for_system("fedora")
    assert not repository.lesson("dnf_01").for_system("ubuntu")


def test_lessons_match_json_schema(data_dir: Path) -> None:
    """The editor schema and the parser must describe the same format."""
    schema = json.loads((data_dir / "schemas" / "lesson.schema.json").read_text(encoding="utf-8"))
    for path in sorted((data_dir / "lessons").glob("**/*.yaml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        try:
            jsonschema.validate(document, schema)
        except jsonschema.ValidationError as exc:
            pytest.fail(f"{path.name}: {exc.message} at {list(exc.absolute_path)}")


def test_example_lessons_still_parse() -> None:
    """The plan's example lessons must not drift away from the parser."""
    examples = Path(__file__).resolve().parents[1] / "docs" / "examples" / "lessons"
    paths = sorted(examples.glob("*.yaml"))
    assert paths, "example lessons are missing"
    for path in paths:
        lesson = load_lesson(path)
        assert lesson.title.get("de")
        assert lesson.tasks
        for task in lesson.tasks:
            for index, check in enumerate(task.checks):
                issues = validate_check(check, f"{task.id}.checks[{index}]", path.name)
                assert issues == [], "\n".join(str(issue) for issue in issues)
