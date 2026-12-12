"""Parser and expansion tests, exercised through a real sandbox session."""

from __future__ import annotations

from linuxshell_academy.content.models import Lesson
from linuxshell_academy.sandbox.session import SandboxSession


def run(session: SandboxSession, line: str):
    return session.run(line)


def test_quotes_keep_spaces(session_factory, repository) -> None:
    lesson: Lesson = repository.lesson("basics_01")
    session = session_factory(lesson)
    result = run(session, 'echo "hello   world"')
    assert result.exit_code == 0
    assert result.stdout.strip() == "hello   world"


def test_single_quotes_do_not_expand(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    result = run(session, "export NAME=learner")
    assert result.exit_code == 0
    result = run(session, "echo '$NAME'")
    assert result.stdout.strip() == "$NAME"
    result = run(session, 'echo "$NAME"')
    assert result.stdout.strip() == "learner"


def test_pipe_chain_counts_lines(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    session.vfs.write("/home/learner/list.txt", "banana\napple\napple\n")
    result = run(session, "cat list.txt | sort | uniq -c")
    assert result.exit_code == 0
    assert "2 apple" in result.stdout
    assert "1 banana" in result.stdout


def test_redirect_writes_file(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    result = run(session, "echo hello > out.txt")
    assert result.exit_code == 0
    assert session.vfs.read("/home/learner/out.txt") == "hello\n"


def test_append_redirect(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    run(session, "echo one > log.txt")
    run(session, "echo two >> log.txt")
    assert session.vfs.read("/home/learner/log.txt") == "one\ntwo\n"


def test_and_or_short_circuit(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    result = run(session, "false && echo no")
    assert "no" not in result.stdout
    result = run(session, "false || echo yes")
    assert result.stdout.strip() == "yes"


def test_unclosed_quote_reports_syntax_error(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    result = run(session, 'echo "unterminated')
    assert result.exit_code == 2
    assert result.stderr


def test_history_records_argv(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    run(session, "cd projects")
    assert session.history[-1].argv == ["cd", "projects"]
    assert session.history[-1].cwd_after == "/home/learner/projects"


def test_cd_without_argument_goes_home(session_factory, repository) -> None:
    session = session_factory(repository.lesson("basics_01"))
    run(session, "cd")
    assert session.cwd == "/home/learner"
