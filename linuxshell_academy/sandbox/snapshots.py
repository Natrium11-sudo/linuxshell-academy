"""Persist practice environments between app starts."""

from __future__ import annotations

import json
from pathlib import Path

from .session import SandboxSession

SNAPSHOT_VERSION = 1


class SandboxStore:
    """Stores JSON snapshots per lesson and per task in the user data directory."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    @staticmethod
    def task_key(lesson_id: str, task_id: str) -> str:
        """Snapshot key for the state a task started with."""
        return f"{lesson_id}__{task_id}"

    def _path(self, key: str) -> Path:
        safe = "".join(char for char in key if char.isalnum() or char in "-_")
        return self.directory / f"{safe}.json"

    def save(self, key: str, session: SandboxSession) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        payload = {"version": SNAPSHOT_VERSION, "session": session.snapshot()}
        try:
            self._path(key).write_text(json.dumps(payload), encoding="utf-8")
        except OSError:
            return  # a read-only home must not break practice

    def load(self, key: str) -> dict | None:
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(payload, dict) or payload.get("version") != SNAPSHOT_VERSION:
            return None
        session = payload.get("session")
        return session if isinstance(session, dict) else None

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except OSError:
            pass

    def reset_all(self) -> None:
        if not self.directory.is_dir():
            return
        for path in self.directory.glob("*.json"):
            try:
                path.unlink()
            except OSError:
                continue
