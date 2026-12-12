"""The optional AI assistant: client, ``man`` integration and lesson authoring."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from linuxshell_academy.ai.client import AIClient, AIConfig, AIError
from linuxshell_academy.ai.service import AIService, extract_yaml
from linuxshell_academy.content.repository import ContentRepository
from linuxshell_academy.storage.settings import SettingsStore

LESSON = """\
schema_version: 1
id: ai_pwd_intro
module: 02_filesystem
order: 90
level: beginner
estimated_minutes: 5
title:
  en: "Where am I?"
  de: "Wo bin ich?"
summary:
  en: "Print the working directory."
  de: "Das Arbeitsverzeichnis ausgeben."
goals:
  en:
    - "Run pwd and read the result"
  de:
    - "pwd ausführen und das Ergebnis lesen"
theory:
  - heading:
      en: "pwd"
      de: "pwd"
    body:
      en: "`pwd` prints the directory you are in."
      de: "`pwd` gibt das Verzeichnis aus, in dem du bist."
examples:
  - command: "pwd"
    explanation:
      en: "Prints an absolute path."
      de: "Gibt einen absoluten Pfad aus."
environment:
  base: learner_home
  cwd: /home/learner
tasks:
  - id: task_1
    text:
      en: "Run pwd."
      de: "Führe pwd aus."
    solution:
      commands: ["pwd"]
    checks:
      - type: command_executed
        argv: ["pwd"]
quiz:
  - id: quiz_1
    question:
      en: "What does pwd print?"
      de: "Was gibt pwd aus?"
    options:
      - text:
          en: "The current directory"
          de: "Das aktuelle Verzeichnis"
        correct: true
      - text:
          en: "The hostname"
          de: "Den Hostnamen"
    explanation:
      en: "pwd means print working directory."
      de: "pwd heißt print working directory."
related_commands: [pwd]
"""


def chat_response(text: str) -> str:
    return json.dumps({"choices": [{"message": {"role": "assistant", "content": text}}]})


class FakeTransport:
    """Answers like an OpenAI-compatible API and records the requests."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.requests: list[tuple[str, dict, dict]] = []

    def __call__(self, url: str, body: bytes, headers: dict, timeout: float) -> str:
        self.requests.append((url, json.loads(body.decode("utf-8")), headers))
        if not self.answers:
            raise AIError("no more answers")
        return chat_response(self.answers.pop(0))


def assistant(
    repository: ContentRepository,
    settings: SettingsStore,
    transport: FakeTransport,
    lessons_dir: Path,
    *,
    on_created=None,
) -> AIService:
    settings.set("ai_enabled", "true")
    settings.set("ai_model", "test-model")
    return AIService(
        repository,
        settings,
        lessons_dir=lessons_dir,
        client_factory=lambda config: AIClient(config, transport=transport),
        on_created=on_created,
    )


# ----------------------------------------------------------------------- client
def test_client_parses_chat_completions_and_sends_the_key() -> None:
    transport = FakeTransport("hello")
    client = AIClient(
        AIConfig(base_url="http://localhost:11434/v1", model="llama3", api_key="secret"),
        transport=transport,
    )
    answer = client.chat([{"role": "user", "content": "hi"}])
    assert answer == "hello"
    url, payload, headers = transport.requests[0]
    assert url == "http://localhost:11434/v1/chat/completions"
    assert payload["model"] == "llama3"
    assert headers["Authorization"] == "Bearer secret"


def test_client_requires_a_model() -> None:
    with pytest.raises(AIError):
        AIClient(AIConfig(model=""), transport=FakeTransport("x")).chat([{"role": "user", "content": "hi"}])


def test_client_surfaces_transport_errors() -> None:
    def broken(url: str, body: bytes, headers: dict, timeout: float) -> str:
        raise AIError("HTTP 401: bad key")

    client = AIClient(AIConfig(model="test"), transport=broken)
    with pytest.raises(AIError, match="401"):
        client.chat([{"role": "user", "content": "hi"}])


def test_extract_yaml_reads_the_fenced_block() -> None:
    answer = "Sure!\n```yaml\nschema_version: 1\nid: x\n```\n"
    assert extract_yaml(answer) == "schema_version: 1\nid: x"


# ------------------------------------------------------------------------- man
def test_man_ask_answers_in_the_practice_shell(repository, settings, session_factory, tmp_path) -> None:
    transport = FakeTransport("`pwd` prints the directory you are in.")
    service = assistant(repository, settings, transport, tmp_path / "lessons")
    session = session_factory(repository.lesson("filesystem_01"))
    session.ai = service
    result = session.run("man --ask how do I see where I am")
    assert result.exit_code == 0
    assert "pwd" in result.stdout
    assert transport.requests[0][1]["messages"][-1]["content"] == "how do I see where I am"


def test_man_ask_is_off_by_default(repository, session_factory) -> None:
    session = session_factory(repository.lesson("filesystem_01"))
    result = session.run("man --ask anything")
    assert result.exit_code == 1
    assert "F4" in result.stderr  # points at the settings


def test_man_learn_writes_a_validated_lesson(data_dir, settings, session_factory, tmp_path) -> None:
    lessons_dir = tmp_path / "lessons"
    repository = ContentRepository(data_dir, extra_lesson_dirs=(lessons_dir,))
    created: list[str] = []

    def on_created(lesson) -> None:
        created.append(lesson.id)
        repository.reload()

    service = assistant(
        repository,
        settings,
        FakeTransport(LESSON),
        lessons_dir,
        on_created=on_created,
    )
    session = session_factory(repository.lesson("filesystem_01"))
    session.ai = service
    result = session.run("man --learn pwd for beginners")
    assert result.exit_code == 0, result.stderr
    assert (lessons_dir / "ai_pwd_intro.yaml").is_file()
    assert created == ["ai_pwd_intro"]
    assert repository.lesson("ai_pwd_intro") is not None
    assert "ai_pwd_intro" in result.stdout


def test_man_learn_reports_an_invalid_lesson_and_leaves_no_files(
    data_dir, settings, session_factory, tmp_path
) -> None:
    lessons_dir = tmp_path / "lessons"
    repository = ContentRepository(data_dir, extra_lesson_dirs=(lessons_dir,))
    transport = FakeTransport("this is not a lesson", "this is not a lesson either")
    service = assistant(repository, settings, transport, lessons_dir)
    session = session_factory(repository.lesson("filesystem_01"))
    session.ai = service
    result = session.run("man --learn nonsense")
    assert result.exit_code == 1
    assert "did not produce a valid lesson" in result.stderr
    assert not list(lessons_dir.glob("*.yaml"))
    assert len(transport.requests) == 2  # it retried once with the errors
    assert "failed validation" in transport.requests[1][1]["messages"][-1]["content"]


def test_man_learn_retries_with_the_validator_errors(data_dir, settings, session_factory, tmp_path) -> None:
    lessons_dir = tmp_path / "lessons"
    repository = ContentRepository(data_dir, extra_lesson_dirs=(lessons_dir,))
    broken = LESSON.replace("module: 02_filesystem", "module: 99_unknown")
    service = assistant(repository, settings, FakeTransport(broken, LESSON), lessons_dir)
    session = session_factory(repository.lesson("filesystem_01"))
    session.ai = service
    result = session.run("man --learn where am I")
    assert result.exit_code == 0, result.stderr
    assert (lessons_dir / "ai_pwd_intro.yaml").is_file()
