"""Lesson, task and quiz progress."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .db import Database

NOT_STARTED = "not_started"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"


@dataclass(frozen=True)
class TaskState:
    """Progress of a single task."""

    solved: bool = False
    attempts: int = 0
    hint_used: bool = False


class ProgressStore:
    """Persists which tasks are solved, how often they were attempted, and more."""

    def __init__(self, db: Database) -> None:
        self._db = db

    # ------------------------------------------------------------------ lessons
    def lesson_status(self, lesson_id: str) -> str:
        row = self._db.connection.execute(
            "SELECT status FROM lesson_progress WHERE lesson_id = ?", (lesson_id,)
        ).fetchone()
        return str(row["status"]) if row else NOT_STARTED

    def touch_lesson(self, lesson_id: str) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO lesson_progress(lesson_id, status, updated_at) "
                "VALUES(?, ?, datetime('now')) "
                "ON CONFLICT(lesson_id) DO UPDATE SET updated_at = datetime('now')",
                (lesson_id, IN_PROGRESS),
            )

    def complete_lesson(self, lesson_id: str) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO lesson_progress(lesson_id, status, updated_at) "
                "VALUES(?, ?, datetime('now')) "
                "ON CONFLICT(lesson_id) DO UPDATE SET status = excluded.status, "
                "updated_at = datetime('now')",
                (lesson_id, COMPLETED),
            )

    # -------------------------------------------------------------------- tasks
    def task_state(self, lesson_id: str, task_id: str) -> TaskState:
        row = self._db.connection.execute(
            "SELECT solved, attempts, hint_used FROM task_progress "
            "WHERE lesson_id = ? AND task_id = ?",
            (lesson_id, task_id),
        ).fetchone()
        if row is None:
            return TaskState()
        return TaskState(
            solved=bool(row["solved"]),
            attempts=int(row["attempts"]),
            hint_used=bool(row["hint_used"]),
        )

    def task_states(self, lesson_id: str) -> dict[str, TaskState]:
        rows = self._db.connection.execute(
            "SELECT task_id, solved, attempts, hint_used FROM task_progress WHERE lesson_id = ?",
            (lesson_id,),
        ).fetchall()
        return {
            str(row["task_id"]): TaskState(
                solved=bool(row["solved"]),
                attempts=int(row["attempts"]),
                hint_used=bool(row["hint_used"]),
            )
            for row in rows
        }

    def record_attempt(self, lesson_id: str, task_id: str, solved: bool) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO task_progress(lesson_id, task_id, solved, attempts, updated_at) "
                "VALUES(?, ?, ?, 1, datetime('now')) "
                "ON CONFLICT(lesson_id, task_id) DO UPDATE SET "
                "attempts = attempts + 1, "
                "solved = MAX(solved, excluded.solved), "
                "updated_at = datetime('now')",
                (lesson_id, task_id, 1 if solved else 0),
            )

    def record_hint(self, lesson_id: str, task_id: str) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO task_progress(lesson_id, task_id, hint_used, updated_at) "
                "VALUES(?, ?, 1, datetime('now')) "
                "ON CONFLICT(lesson_id, task_id) DO UPDATE SET hint_used = 1, "
                "updated_at = datetime('now')",
                (lesson_id, task_id),
            )

    # --------------------------------------------------------------------- quiz
    def record_quiz(self, lesson_id: str, quiz_id: str, correct: bool) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "INSERT INTO quiz_progress(lesson_id, quiz_id, attempts, correct) "
                "VALUES(?, ?, 1, ?) "
                "ON CONFLICT(lesson_id, quiz_id) DO UPDATE SET "
                "attempts = attempts + 1, correct = MAX(correct, excluded.correct)",
                (lesson_id, quiz_id, 1 if correct else 0),
            )

    def quiz_correct(self, lesson_id: str, quiz_id: str) -> bool:
        row = self._db.connection.execute(
            "SELECT correct FROM quiz_progress WHERE lesson_id = ? AND quiz_id = ?",
            (lesson_id, quiz_id),
        ).fetchone()
        return bool(row["correct"]) if row else False

    # ------------------------------------------------------------------ summary
    def summary(self, lesson_ids: Mapping[str, tuple[str, ...]]) -> dict[str, int]:
        """Aggregate counts for the home and progress screens."""
        solved_tasks = 0
        total_tasks = 0
        completed_lessons = 0
        started_lessons = 0
        for lesson_id, task_ids in lesson_ids.items():
            states = self.task_states(lesson_id)
            total_tasks += len(task_ids)
            solved_tasks += sum(1 for state in states.values() if state.solved)
            status = self.lesson_status(lesson_id)
            if status == COMPLETED:
                completed_lessons += 1
            elif status == IN_PROGRESS:
                started_lessons += 1
        return {
            "lessons_total": len(lesson_ids),
            "lessons_completed": completed_lessons,
            "lessons_started": started_lessons,
            "tasks_total": total_tasks,
            "tasks_solved": solved_tasks,
        }

    # -------------------------------------------------------------------- reset
    def reset_lesson(self, lesson_id: str) -> None:
        with self._db.connection:
            self._db.connection.execute(
                "DELETE FROM task_progress WHERE lesson_id = ?", (lesson_id,)
            )
            self._db.connection.execute(
                "DELETE FROM quiz_progress WHERE lesson_id = ?", (lesson_id,)
            )
            self._db.connection.execute(
                "DELETE FROM lesson_progress WHERE lesson_id = ?", (lesson_id,)
            )

    def reset_all(self) -> None:
        with self._db.connection:
            self._db.connection.execute("DELETE FROM task_progress")
            self._db.connection.execute("DELETE FROM quiz_progress")
            self._db.connection.execute("DELETE FROM lesson_progress")
