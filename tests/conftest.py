"""Shared fixtures: content directory, repository, temporary database, sessions."""

from __future__ import annotations

from pathlib import Path

import pytest

from linuxshell_academy.checker import check_task
from linuxshell_academy.checker.engine import localized_hints
from linuxshell_academy.content.models import Lesson
from linuxshell_academy.content.repository import ContentRepository
from linuxshell_academy.i18n.translator import Translator
from linuxshell_academy.sandbox.fixtures import build_vfs, load_fixture, merge_environment, sim_state_from
from linuxshell_academy.sandbox.safety import SafetyScanner
from linuxshell_academy.sandbox.session import SandboxSession
from linuxshell_academy.storage.db import Database
from linuxshell_academy.storage.progress import ProgressStore
from linuxshell_academy.storage.settings import SettingsStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR


@pytest.fixture(scope="session")
def repository(data_dir: Path) -> ContentRepository:
    return ContentRepository(data_dir)


@pytest.fixture(scope="session")
def translator(data_dir: Path) -> Translator:
    return Translator(data_dir, "en")


@pytest.fixture()
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "state.db")
    yield database
    database.close()


@pytest.fixture()
def progress(db: Database) -> ProgressStore:
    return ProgressStore(db)


@pytest.fixture()
def settings(db: Database) -> SettingsStore:
    return SettingsStore(db)


def build_session(data_dir: Path, lesson: Lesson, *, locale: str = "en") -> SandboxSession:
    """Create a fresh practice session for a lesson's environment."""
    fixture = load_fixture(data_dir, lesson.environment.base)
    merged = merge_environment(
        fixture,
        cwd=lesson.environment.cwd,
        entries=list(lesson.environment.entries),
        pacman=lesson.environment.pacman,
        packages=lesson.environment.packages,
    )
    vfs = build_vfs(merged)
    repository = ContentRepository(data_dir)
    reference = repository.reference_data()
    translator = Translator(data_dir, locale)
    session = SandboxSession(
        vfs,
        cwd=merged.cwd,
        system=merged.system,
        sim_state=sim_state_from(merged),
        msg=translator.t,
        safety=SafetyScanner.from_data(data_dir),
        reference=reference,
        use_real_man=False,
    )
    session.locale = locale
    return session


def run_solutions(lesson: Lesson, session: SandboxSession) -> list[str]:
    """Run every task solution and return a list of failures."""
    failures: list[str] = []
    for task in lesson.tasks:
        for command in task.solution.commands:
            # A solution command may fail on purpose (e.g. sudo in a rootless
            # environment), so the checks below are the contract, not exit codes.
            session.run(command)
        outcome = check_task(task, session, fail_hints=localized_hints(task, "en"))
        for check in outcome.failed:
            failures.append(f"{lesson.id}/{task.id}: {check.check} -> {check.reason} {dict(check.params)}")
    return failures


@pytest.fixture()
def session_factory(data_dir: Path):
    def factory(lesson: Lesson, *, locale: str = "en") -> SandboxSession:
        return build_session(data_dir, lesson, locale=locale)

    return factory
