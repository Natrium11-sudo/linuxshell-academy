"""SQLite connection handling and schema migrations."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

_MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS lesson_progress (
        lesson_id  TEXT PRIMARY KEY,
        status     TEXT NOT NULL DEFAULT 'in_progress',
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS task_progress (
        lesson_id  TEXT NOT NULL,
        task_id    TEXT NOT NULL,
        solved     INTEGER NOT NULL DEFAULT 0,
        attempts   INTEGER NOT NULL DEFAULT 0,
        hint_used  INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (lesson_id, task_id)
    );
    CREATE TABLE IF NOT EXISTS quiz_progress (
        lesson_id  TEXT NOT NULL,
        quiz_id    TEXT NOT NULL,
        attempts   INTEGER NOT NULL DEFAULT 0,
        correct    INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (lesson_id, quiz_id)
    );
    """,
}


class Database:
    """Thin wrapper around :mod:`sqlite3` with sequential migrations."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def _migrate(self) -> None:
        current = int(self.connection.execute("PRAGMA user_version").fetchone()[0])
        for version in sorted(_MIGRATIONS):
            if version > current:
                with self.connection:
                    self.connection.executescript(_MIGRATIONS[version])
                    self.connection.execute(f"PRAGMA user_version = {version}")
                current = version

    @property
    def schema_version(self) -> int:
        return int(self.connection.execute("PRAGMA user_version").fetchone()[0])

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> Database:  # pragma: no cover - convenience
        return self

    def __exit__(self, *exc_info: object) -> None:  # pragma: no cover
        self.close()
