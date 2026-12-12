"""Export and import learner progress as a portable JSON file.

Only progress is transferred (lesson status, task attempts, quiz results);
settings and sandbox snapshots stay local, because they describe this machine
and the current exercise state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .db import Database

FORMAT = "linuxshell-academy-progress"
FORMAT_VERSION = 1


def _rows(payload: dict[str, Any], key: str) -> list[dict[str, Any]]:
    rows = payload.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"'{key}' must be a list of objects")
    return rows


def export_progress(db: Database, path: Path) -> dict[str, int]:
    """Write the current progress to ``path`` and return row counts."""
    connection = db.connection
    lessons = [
        dict(row)
        for row in connection.execute(
            "SELECT lesson_id, status, updated_at FROM lesson_progress"
        )
    ]
    tasks = [
        dict(row)
        for row in connection.execute(
            "SELECT lesson_id, task_id, solved, attempts, hint_used, updated_at FROM task_progress"
        )
    ]
    quizzes = [
        dict(row)
        for row in connection.execute(
            "SELECT lesson_id, quiz_id, attempts, correct FROM quiz_progress"
        )
    ]
    payload = {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "lessons": lessons,
        "tasks": tasks,
        "quizzes": quizzes,
    }
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"lessons": len(lessons), "tasks": len(tasks), "quizzes": len(quizzes)}


def import_progress(db: Database, path: Path) -> dict[str, int]:
    """Merge a progress file into the database and return the imported counts.

    Importing never lowers progress: ``solved``/``correct``/``hint_used`` keep
    their maximum and attempts are added, so importing an older backup cannot
    undo work done since.
    """
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read progress file: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise ValueError("not an LinuxShell Academy progress file")
    if payload.get("version") != FORMAT_VERSION:
        raise ValueError(f"unsupported progress version: {payload.get('version')!r}")

    lessons = _rows(payload, "lessons")
    tasks = _rows(payload, "tasks")
    quizzes = _rows(payload, "quizzes")

    with db.connection:
        for row in lessons:
            db.connection.execute(
                "INSERT INTO lesson_progress(lesson_id, status, updated_at) "
                "VALUES(?, ?, COALESCE(?, datetime('now'))) "
                "ON CONFLICT(lesson_id) DO UPDATE SET status = excluded.status, "
                "updated_at = excluded.updated_at",
                (str(row["lesson_id"]), str(row["status"]), row.get("updated_at")),
            )
        for row in tasks:
            db.connection.execute(
                "INSERT INTO task_progress(lesson_id, task_id, solved, attempts, hint_used, updated_at) "
                "VALUES(?, ?, ?, ?, ?, COALESCE(?, datetime('now'))) "
                "ON CONFLICT(lesson_id, task_id) DO UPDATE SET "
                "solved = MAX(solved, excluded.solved), "
                "attempts = attempts + excluded.attempts, "
                "hint_used = MAX(hint_used, excluded.hint_used), "
                "updated_at = excluded.updated_at",
                (
                    str(row["lesson_id"]),
                    str(row["task_id"]),
                    int(bool(row.get("solved"))),
                    int(row.get("attempts") or 0),
                    int(bool(row.get("hint_used"))),
                    row.get("updated_at"),
                ),
            )
        for row in quizzes:
            db.connection.execute(
                "INSERT INTO quiz_progress(lesson_id, quiz_id, attempts, correct) "
                "VALUES(?, ?, ?, ?) "
                "ON CONFLICT(lesson_id, quiz_id) DO UPDATE SET "
                "attempts = attempts + excluded.attempts, "
                "correct = MAX(correct, excluded.correct)",
                (
                    str(row["lesson_id"]),
                    str(row["quiz_id"]),
                    int(row.get("attempts") or 0),
                    int(bool(row.get("correct"))),
                ),
            )
    return {"lessons": len(lessons), "tasks": len(tasks), "quizzes": len(quizzes)}
