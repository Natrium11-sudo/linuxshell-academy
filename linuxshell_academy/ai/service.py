"""The optional AI assistant: answers questions and writes new lessons.

A generated lesson is never trusted blindly. It is parsed with the normal lesson
parser, checked by the same validator as the shipped content, and every task
solution is executed in the simulated shell to prove that its checks pass. Only
then the YAML is written to the user's lesson directory.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from pathlib import Path

from .. import config
from ..content.models import Lesson
from ..content.parser import ContentError, load_lesson
from ..content.repository import ContentRepository
from ..content.validator import validate_lesson, validate_task_solutions
from ..storage.settings import SettingsStore
from .client import DEFAULT_BASE_URL, AIClient, AIConfig, AIError

MAX_ATTEMPTS = 2
MAX_ISSUES_IN_FEEDBACK = 12

_FENCE = re.compile(r"```(?:ya?ml)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_ID = re.compile(r"^[a-z0-9_]+$")

TUTOR_PROMPT = """You are the tutor of LinuxShell Academy, a terminal app that teaches the Arch Linux \
command line inside a simulated shell. Answer the learner's question directly and briefly \
(at most 25 lines), in the language named at the end. Use concrete commands, explain risky \
steps, and remember that the practice shell cannot touch the real system and has no network. \
If a command is not part of the practice shell, say so and name the real GNU/Linux command."""

LESSON_RULES = """You write one lesson for LinuxShell Academy, a terminal app that teaches the Arch Linux \
command line by doing. The lesson runs in a simulated shell over a virtual filesystem.

Return YAML only, inside a single ```yaml fenced block and nothing else.

Hard rules
- Top-level keys: schema_version (must be 1), id, module, order, level, estimated_minutes,
  title, summary, goals, theory, examples, environment, tasks, quiz, related_commands, tags.
- Every human-readable text is a mapping with both "en" and "de" (for example
  `title: {en: "...", de: "..."}`). German must be natural German, not word-by-word.
- goals and common_mistakes are mappings with "en" and "de" lists of the same length.
- id must match ^[a-z0-9_]+$ and start with "ai_".
- module must be one of the module ids listed below.
- order is an integer; use 90 for a generated lesson.
- level is beginner, intermediate or advanced.
- environment.base is one of the bundled fixtures listed below; environment.cwd must be an
  absolute path that exists in that fixture.
- Solutions may only use commands that exist in the simulated shell (list below).
- Every task needs one to three checks from this exact list, with these exact parameters:
  * command_executed: argv: [word, ...] (the recorded argv of a finished command),
    optional match: contains, optional ignore_exit_code: true
  * commands_in_order: sequence: [[command, arg], ...]
  * current_directory_is: path: /absolute/path
  * path_exists: path: /absolute/path, optional kind: file|dir|symlink
  * path_absent: path: /absolute/path
  * permissions_are: path: /absolute/path, mode: "0644", optional owner: learner|root
  * file_contents: path: /absolute/path plus exactly one of equals, contains or regex
  * listing_equals: path: /absolute/path, entries: [name, ...], optional hidden: ignore
  * output_matches: pattern: <regex>, optional scope: last|all, stream: stdout|stderr|both
  * exit_code_is: value: 0
  * sim_state: package: <name>, optional field: installed|version|reason, optional value
- Checks inspect the state after the solution ran; they never compare typed text. The solution
  commands must make every check of the task pass.
- The learner is the normal user "learner" (uid 1000, home /home/learner); there is no root,
  no network and pacman only simulates packages.
- Write three tasks with short hints, and two quiz questions with exactly one correct option
  each plus an explanation.
- related_commands may only contain names from the command list below.
- Keep theory to two or three short sections; use backticks for commands and paths.
"""

LESSON_EXAMPLE = """Shape reference (replace all content, do not copy this lesson):

schema_version: 1
id: ai_grep_basics
module: 05_text
order: 90
level: beginner
estimated_minutes: 10
tags: [grep, pipes]
title:
  en: "Filtering output with grep"
  de: "Ausgaben mit grep filtern"
summary:
  en: "Keep only the lines you are looking for."
  de: "Behalte nur die Zeilen, die du suchst."
goals:
  en:
    - "Find a word in a file with grep"
    - "Read the matching lines"
  de:
    - "Ein Wort mit grep in einer Datei finden"
    - "Die passenden Zeilen lesen"
theory:
  - heading:
      en: "grep keeps matching lines"
      de: "grep behält passende Zeilen"
    body:
      en: "`grep coffee notes.txt` prints every line of the file that contains the word."
      de: "`grep coffee notes.txt` gibt jede Zeile der Datei aus, die das Wort enthält."
examples:
  - command: "grep coffee notes.txt"
    explanation:
      en: "Prints the line with coffee and nothing else."
      de: "Gibt die Zeile mit coffee aus und sonst nichts."
environment:
  base: learner_home
  cwd: /home/learner
tasks:
  - id: task_1
    text:
      en: "Search for the word coffee in notes.txt."
      de: "Suche das Wort coffee in notes.txt."
    hint:
      en: "`grep <word> <file>`"
      de: "`grep <wort> <datei>`"
    solution:
      commands: ["grep coffee notes.txt"]
      explanation:
        en: "grep prints the matching line."
        de: "grep gibt die passende Zeile aus."
    checks:
      - type: command_executed
        argv: ["grep", "coffee", "notes.txt"]
      - type: output_matches
        pattern: "^coffee$"
        scope: last
quiz:
  - id: quiz_1
    question:
      en: "What does grep print?"
      de: "Was gibt grep aus?"
    options:
      - text:
          en: "The lines that contain the pattern"
          de: "Die Zeilen, die das Muster enthalten"
        correct: true
      - text:
          en: "The whole file"
          de: "Die ganze Datei"
        correct: false
    explanation:
      en: "grep filters, it does not copy files."
      de: "grep filtert, es kopiert keine Dateien."
related_commands: [grep]
"""


def extract_yaml(answer: str) -> str:
    """Return the YAML inside a fenced block, or the raw answer."""
    blocks = _FENCE.findall(answer)
    for block in blocks:
        if "schema_version" in block:
            return block.strip("\n")
    if blocks:
        return blocks[0].strip("\n")
    return answer.strip()


def _implemented_commands() -> set[str]:
    from ..sandbox.commands import (  # noqa: F401  (registration side effects)
        filesystem,
        pacman_sim,
        permissions,
        registry,
        system,
        text,
        tooling,
    )

    return set(registry.names())


def _fixture_bases(repository: ContentRepository) -> list[tuple[str, str]]:
    """Fixture names with their working directory, for the prompt."""
    bases: list[tuple[str, str]] = []
    directory = Path(repository.data_dir) / "fixtures"
    if directory.is_dir():
        for path in sorted(directory.glob("*.yaml")):
            try:
                import yaml

                raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            except (OSError, ValueError):
                continue
            if isinstance(raw, dict):
                bases.append((str(raw.get("base", path.stem)), str(raw.get("cwd", "/"))))
    return bases or [("learner_home", "/home/learner")]


def lesson_system_prompt(repository: ContentRepository) -> str:
    """Build the generator prompt from the content that really exists."""
    modules = ", ".join(
        f"{module.id} ({module.title.get('en')})"
        for module in sorted(repository.modules.values(), key=lambda item: item.order)
    )
    fixtures = "; ".join(f"{name} (cwd {cwd})" for name, cwd in _fixture_bases(repository))
    commands = ", ".join(sorted(_implemented_commands()))
    return (
        f"{LESSON_RULES}\n"
        f"Available module ids: {modules or '05_text'}\n"
        f"Available fixtures: {fixtures}\n"
        f"Commands of the simulated shell: {commands}\n\n"
        f"{LESSON_EXAMPLE}"
    )


class _InvalidLesson(Exception):
    """A generated lesson failed the content checks."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = issues
        super().__init__("; ".join(issues[:3]))


class AIService:
    """Settings-aware facade the sandbox shell talks to."""

    def __init__(
        self,
        repository: ContentRepository,
        settings: SettingsStore,
        *,
        lessons_dir: Path | None = None,
        client_factory: Callable[[AIConfig], AIClient] | None = None,
        on_created: Callable[[Lesson], None] | None = None,
    ) -> None:
        self.repository = repository
        self.settings = settings
        self.lessons_dir = Path(lessons_dir) if lessons_dir else config.user_lessons_dir()
        self._client_factory = client_factory
        self.on_created = on_created
        self.created: list[Lesson] = []

    # ------------------------------------------------------------------ config
    @property
    def enabled(self) -> bool:
        return self.settings.get_bool("ai_enabled", default=False)

    def client(self) -> AIClient:
        config_ = AIConfig(
            base_url=self.settings.ai_base_url.strip() or DEFAULT_BASE_URL,
            model=self.settings.ai_model.strip(),
            api_key=self.settings.ai_api_key,
        )
        if not config_.model:
            raise AIError("no model configured — set one in F4 Settings")
        if self._client_factory is not None:
            return self._client_factory(config_)
        return AIClient(config_)

    def take_created(self) -> list[Lesson]:
        created, self.created = self.created, []
        return created

    # ------------------------------------------------------------------ asking
    def ask(self, question: str, locale: str = "en") -> str:
        question = question.strip()
        if not question:
            raise AIError("empty question")
        language = "German" if locale == "de" else "English"
        messages = [
            {"role": "system", "content": f"{TUTOR_PROMPT}\nAnswer in {language}."},
            {"role": "user", "content": question},
        ]
        return self.client().chat(messages, max_tokens=1200)

    # ----------------------------------------------------------- lesson author
    def create_lesson(self, topic: str, locale: str = "en") -> Lesson:
        topic = topic.strip()
        if not topic:
            raise AIError("empty topic")
        if not self.enabled:
            raise AIError("the AI assistant is disabled")
        client = self.client()
        language = "German" if locale == "de" else "English"
        messages: list[dict[str, str]] = [
            {"role": "system", "content": lesson_system_prompt(self.repository)},
            {
                "role": "user",
                "content": (
                    f"Create a complete lesson about: {topic}\n"
                    f"Write both languages; the German version is read by German learners ({language})."
                ),
            },
        ]
        issues: list[str] = []
        previous = ""
        for attempt in range(MAX_ATTEMPTS):
            if attempt and previous:
                messages.append({"role": "assistant", "content": previous})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "This YAML failed validation:\n"
                            + "\n".join(f"- {issue}" for issue in issues[:MAX_ISSUES_IN_FEEDBACK])
                            + "\nFix every problem and return the complete corrected YAML only."
                        ),
                    }
                )
            answer = client.chat(messages, max_tokens=4000)
            previous = answer
            try:
                text, lesson = self._parse(extract_yaml(answer))
            except _InvalidLesson as exc:
                issues = exc.issues
                continue
            except (ContentError, AIError) as exc:
                issues = [str(exc)]
                continue
            self.lessons_dir.mkdir(parents=True, exist_ok=True)
            final = self.lessons_dir / f"{lesson.id}.yaml"
            final.write_text(text + "\n", encoding="utf-8")
            self.created.append(lesson)
            if self.on_created is not None:
                self.on_created(lesson)
            return lesson
        raise AIError("the model did not produce a valid lesson: " + " | ".join(issues[:4]))

    def _parse(self, text: str) -> tuple[str, Lesson]:
        """Parse and validate the answer in a scratch directory."""
        if not text.strip():
            raise _InvalidLesson(["the answer was empty"])
        # The draft must live outside the lesson directory: the repository reads
        # that directory and would otherwise see the half-checked file.
        with tempfile.TemporaryDirectory(prefix="linuxshell-ai-") as scratch:
            draft = Path(scratch) / "lesson.yaml"
            draft.write_text(text + "\n", encoding="utf-8")
            try:
                lesson = load_lesson(draft)
            except ContentError as exc:
                raise _InvalidLesson([str(exc)]) from exc
            issues = self._issues(lesson)
        if issues:
            raise _InvalidLesson(issues)
        return text, lesson

    def _issues(self, lesson: Lesson) -> list[str]:
        issues: list[str] = []
        if not _ID.fullmatch(lesson.id):
            issues.append(f"invalid id {lesson.id!r}: only a-z, 0-9 and _ are allowed")
        if self.repository.module(lesson.module) is None:
            known = ", ".join(sorted(self.repository.modules)) or "no modules"
            issues.append(f"unknown module {lesson.module!r} (known: {known})")
        if (self.lessons_dir / f"{lesson.id}.yaml").exists() or any(
            existing.id == lesson.id for existing in self.repository.lessons
        ):
            issues.append(f"the id {lesson.id!r} already exists; choose a new id")
        if issues:
            return issues
        known_ids = {existing.id for existing in self.repository.lessons}
        known_commands = set(self.repository.commands) | _implemented_commands()
        issues.extend(str(issue) for issue in validate_lesson(lesson, known_commands, known_ids))
        if issues:
            return issues
        issues.extend(
            str(issue)
            for issue in validate_task_solutions(lesson, self.repository.data_dir, self.repository.reference_data())
        )
        return issues
