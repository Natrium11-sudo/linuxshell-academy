"""Load, index and query lessons, commands and modules."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .models import CommandEntry, Lesson, Module
from .parser import ContentError, load_command, load_lesson, load_modules

LEVEL_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}


class ContentRepository:
    """Read-only view over ``data/`` with lazy loading."""

    def __init__(self, data_dir: Path, extra_lesson_dirs: Iterable[Path] = ()) -> None:
        self.data_dir = Path(data_dir)
        #: Directories with additional lessons, e.g. lessons written by the AI.
        self.extra_lesson_dirs = tuple(Path(directory) for directory in extra_lesson_dirs)
        self._lessons: dict[str, Lesson] | None = None
        self._commands: dict[str, CommandEntry] | None = None
        self._modules: dict[str, Module] | None = None
        self.errors: list[str] = []

    def reload(self) -> None:
        """Drop the cached content so newly written lesson files show up."""
        self._lessons = None
        self._commands = None
        self._modules = None
        self.errors.clear()

    def _lesson_paths(self) -> list[Path]:
        paths = sorted((self.data_dir / "lessons").glob("**/*.yaml"))
        for directory in self.extra_lesson_dirs:
            if directory.is_dir():
                paths.extend(sorted(directory.glob("**/*.yaml")))
        # Hidden files are drafts, never lessons.
        return [path for path in paths if not path.name.startswith(".")]

    # ------------------------------------------------------------------ lessons
    def _load_lessons(self) -> dict[str, Lesson]:
        lessons: dict[str, Lesson] = {}
        for path in self._lesson_paths():
            try:
                lesson = load_lesson(path)
            except ContentError as exc:
                self.errors.append(str(exc))
                continue
            if lesson.id in lessons:
                self.errors.append(f"{path}: duplicate lesson id '{lesson.id}'")
                continue
            lessons[lesson.id] = lesson
        ordered = sorted(
            lessons.values(),
            key=lambda item: (self._module_order(item.module), item.order, LEVEL_ORDER.get(item.level, 9), item.id),
        )
        return {lesson.id: lesson for lesson in ordered}

    def _module_order(self, module_id: str) -> int:
        module = self.modules.get(module_id)
        return module.order if module else 99

    @property
    def lessons(self) -> tuple[Lesson, ...]:
        if self._lessons is None:
            self._lessons = self._load_lessons()
        return tuple(self._lessons.values())

    def lesson(self, lesson_id: str) -> Lesson | None:
        if self._lessons is None:
            self._lessons = self._load_lessons()
        return self._lessons.get(lesson_id)

    def next_lesson(self, lesson_id: str) -> Lesson | None:
        lessons = self.lessons
        for index, lesson in enumerate(lessons):
            if lesson.id == lesson_id and index + 1 < len(lessons):
                return lessons[index + 1]
        return None

    def previous_lesson(self, lesson_id: str) -> Lesson | None:
        lessons = self.lessons
        for index, lesson in enumerate(lessons):
            if lesson.id == lesson_id and index > 0:
                return lessons[index - 1]
        return None

    def lessons_for(self, system: str) -> tuple[Lesson, ...]:
        """Lessons that apply to ``system``, in learning order."""
        return tuple(lesson for lesson in self.lessons if lesson.for_system(system))

    def lessons_by_module(self, system: str | None = None) -> list[tuple[Module, list[Lesson]]]:
        lessons = self.lessons if system is None else self.lessons_for(system)
        grouped: dict[str, list[Lesson]] = {}
        for lesson in lessons:
            grouped.setdefault(lesson.module, []).append(lesson)
        modules = self.modules
        result = []
        for module_id, module_lessons in grouped.items():
            module = modules.get(
                module_id,
                Module(id=module_id, order=99, title=module_lessons[0].title),
            )
            result.append((module, module_lessons))
        return sorted(result, key=lambda pair: pair[0].order)

    def task_index(self) -> dict[str, tuple[str, ...]]:
        return {lesson.id: lesson.task_ids for lesson in self.lessons}

    # ----------------------------------------------------------------- commands
    @property
    def commands(self) -> dict[str, CommandEntry]:
        if self._commands is None:
            commands: dict[str, CommandEntry] = {}
            for path in sorted((self.data_dir / "commands").glob("*.yaml")):
                try:
                    entry = load_command(path)
                except ContentError as exc:
                    self.errors.append(str(exc))
                    continue
                commands[entry.name] = entry
            self._commands = dict(sorted(commands.items()))
        return self._commands

    def command(self, name: str) -> CommandEntry | None:
        return self.commands.get(name)

    def search_commands(self, query: str, locale: str) -> list[CommandEntry]:
        needle = query.strip().lower()
        if not needle:
            return list(self.commands.values())
        matches = []
        for entry in self.commands.values():
            haystack = " ".join(
                [
                    entry.name,
                    entry.short.get(locale),
                    entry.description.get(locale),
                    entry.syntax,
                ]
            ).lower()
            if needle in haystack:
                matches.append(entry)
        return matches

    # ------------------------------------------------------------------ modules
    @property
    def modules(self) -> dict[str, Module]:
        if self._modules is None:
            path = self.data_dir / "modules.yaml"
            try:
                self._modules = load_modules(path)
            except (ContentError, OSError) as exc:
                self.errors.append(str(exc))
                self._modules = {}
        return self._modules

    def module(self, module_id: str) -> Module | None:
        return self.modules.get(module_id)

    # --------------------------------------------------------------------- help
    def reference_data(self):
        """Build the sandbox' offline help tables.

        Help output stays English on purpose: man pages are English on a real
        Arch system, and lesson checks must not depend on the UI language.
        """
        from ..sandbox.session import ReferenceData

        return ReferenceData(
            manpages={name: entry.manual_text("en") for name, entry in self.commands.items()},
            short={name: entry.short.get("en") for name, entry in self.commands.items()},
        )
