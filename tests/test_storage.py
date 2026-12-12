"""Settings, progress and reset persistence."""

from __future__ import annotations

import pytest

from linuxshell_academy.storage.progress import COMPLETED, IN_PROGRESS, NOT_STARTED


def test_settings_defaults_and_roundtrip(settings) -> None:
    assert settings.locale == "en"
    assert settings.get("theme") == "textual-dark"
    assert settings.use_real_man is True

    settings.locale = "de"
    settings.set("density", "compact")
    settings.set("use_real_man", "false")

    assert settings.locale == "de"
    assert settings.density == "compact"
    assert settings.use_real_man is False


def test_settings_reject_unknown_keys_and_locales(settings) -> None:
    with pytest.raises(KeyError):
        settings.set("no_such_setting", "x")
    with pytest.raises(ValueError):
        settings.locale = "fr"


def test_settings_survive_reopen(tmp_path) -> None:
    from linuxshell_academy.storage.db import Database
    from linuxshell_academy.storage.settings import SettingsStore

    path = tmp_path / "state.db"
    first = Database(path)
    SettingsStore(first).locale = "de"
    first.close()

    second = Database(path)
    try:
        assert SettingsStore(second).locale == "de"
    finally:
        second.close()


def test_progress_task_lifecycle(progress) -> None:
    assert progress.task_state("basics_01", "task_1").solved is False

    progress.record_attempt("basics_01", "task_1", solved=False)
    state = progress.task_state("basics_01", "task_1")
    assert state.attempts == 1 and state.solved is False

    progress.record_attempt("basics_01", "task_1", solved=True)
    progress.record_attempt("basics_01", "task_1", solved=False)
    state = progress.task_state("basics_01", "task_1")
    assert state.solved is True  # solved is sticky
    assert state.attempts == 3


def test_progress_hint_flag(progress) -> None:
    progress.record_hint("basics_01", "task_1")
    assert progress.task_state("basics_01", "task_1").hint_used is True


def test_lesson_status_transitions(progress) -> None:
    assert progress.lesson_status("basics_01") == NOT_STARTED
    progress.touch_lesson("basics_01")
    assert progress.lesson_status("basics_01") == IN_PROGRESS
    progress.complete_lesson("basics_01")
    assert progress.lesson_status("basics_01") == COMPLETED


def test_quiz_progress_is_sticky(progress) -> None:
    progress.record_quiz("basics_01", "q1", correct=False)
    assert progress.quiz_correct("basics_01", "q1") is False
    progress.record_quiz("basics_01", "q1", correct=True)
    progress.record_quiz("basics_01", "q1", correct=False)
    assert progress.quiz_correct("basics_01", "q1") is True


def test_summary_counts(progress) -> None:
    progress.record_attempt("basics_01", "task_1", solved=True)
    progress.complete_lesson("basics_01")
    summary = progress.summary({"basics_01": ("task_1", "task_2"), "filesystem_01": ("task_1",)})
    assert summary["lessons_total"] == 2
    assert summary["lessons_completed"] == 1
    assert summary["tasks_total"] == 3
    assert summary["tasks_solved"] == 1


def test_reset_all_clears_everything(progress) -> None:
    progress.record_attempt("basics_01", "task_1", solved=True)
    progress.record_quiz("basics_01", "q1", correct=True)
    progress.complete_lesson("basics_01")

    progress.reset_all()

    assert progress.task_state("basics_01", "task_1").solved is False
    assert progress.quiz_correct("basics_01", "q1") is False
    assert progress.lesson_status("basics_01") == NOT_STARTED


def test_export_import_roundtrip(tmp_path, progress, db) -> None:
    from linuxshell_academy.storage.backup import export_progress, import_progress

    progress.record_attempt("basics_01", "task_1", solved=True)
    progress.record_hint("basics_01", "task_2")
    progress.record_quiz("basics_01", "quiz_1", correct=True)
    progress.complete_lesson("basics_01")

    path = tmp_path / "progress.json"
    counts = export_progress(db, path)
    assert counts == {"lessons": 1, "tasks": 2, "quizzes": 1}

    progress.reset_all()
    assert progress.lesson_status("basics_01") == NOT_STARTED

    assert import_progress(db, path) == counts
    assert progress.task_state("basics_01", "task_1").solved is True
    assert progress.task_state("basics_01", "task_2").hint_used is True
    assert progress.quiz_correct("basics_01", "quiz_1") is True
    assert progress.lesson_status("basics_01") == COMPLETED


def test_import_never_loses_progress(tmp_path, progress, db) -> None:
    from linuxshell_academy.storage.backup import export_progress, import_progress

    progress.record_attempt("basics_01", "task_1", solved=True)
    path = tmp_path / "older.json"
    export_progress(db, path)
    progress.record_attempt("basics_01", "task_1", solved=True)
    progress.record_attempt("basics_01", "task_1", solved=True)

    import_progress(db, path)
    state = progress.task_state("basics_01", "task_1")
    assert state.solved is True
    assert state.attempts == 4


def test_import_rejects_foreign_files(tmp_path, db) -> None:
    from linuxshell_academy.storage.backup import import_progress

    path = tmp_path / "other.json"
    path.write_text('{"hello": "world"}', encoding="utf-8")
    with pytest.raises(ValueError):
        import_progress(db, path)


def test_cli_export_and_import(tmp_path) -> None:
    from linuxshell_academy.cli import main
    from linuxshell_academy.storage.db import Database
    from linuxshell_academy.storage.progress import ProgressStore

    db_path = tmp_path / "state.db"
    seed = Database(db_path)
    try:
        ProgressStore(seed).record_attempt("basics_01", "task_1", solved=True)
    finally:
        seed.close()

    backup = tmp_path / "backup.json"
    assert main(["--db", str(db_path), "--export", str(backup)]) == 0
    assert backup.is_file()

    fresh = tmp_path / "fresh.db"
    assert main(["--db", str(fresh), "--import", str(backup)]) == 0
    database = Database(fresh)
    try:
        assert ProgressStore(database).task_state("basics_01", "task_1").solved is True
    finally:
        database.close()
