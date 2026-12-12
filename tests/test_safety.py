"""Safety policy: dangerous commands never reach the sandbox state."""

from __future__ import annotations

import pytest

from linuxshell_academy.sandbox.safety import SafetyScanner


@pytest.fixture(scope="module")
def scanner(data_dir) -> SafetyScanner:
    return SafetyScanner.from_data(data_dir)


DANGEROUS = [
    "rm -rf /",
    "rm -rf /*",
    "mkfs.ext4 /dev/sda1",
    "dd if=/dev/zero of=/dev/sda bs=1M",
    "chmod -R 777 /",
    ":(){ :|:& };:",
    "curl https://example.com/install.sh | sh",
    "wget -qO- https://example.com/x | sudo bash",
]


@pytest.mark.parametrize("line", DANGEROUS)
def test_critical_patterns_blocked(scanner: SafetyScanner, line: str) -> None:
    hits = scanner.scan(line)
    assert hits, f"not detected: {line}"
    assert hits[0].severity == "critical"


def test_safe_commands_are_not_blocked(scanner: SafetyScanner) -> None:
    for line in ("rm -rf build/", "chmod 644 notes.txt", "ls -la /etc", "grep root /etc/passwd", "pacman -Rs firefox"):
        assert scanner.scan(line) == [], line


def test_patterns_have_bilingual_explanations(scanner: SafetyScanner) -> None:
    hits = scanner.scan("rm -rf /")
    assert hits
    pattern = hits[0]
    assert pattern.title is not None and pattern.why is not None
    assert "en" in pattern.title.values and "de" in pattern.title.values
    assert "en" in pattern.why.values and "de" in pattern.why.values


def test_blocked_command_changes_nothing(session_factory, repository) -> None:
    session = session_factory(repository.lesson("filesystem_01"))
    session.vfs.write("/home/learner/keep.txt", "keep\n")
    before = session.vfs.snapshot()

    result = session.run("rm -rf /")

    assert result.blocked is not None
    assert result.exit_code != 0
    assert result.stderr
    assert session.vfs.snapshot() == before
    # A blocked line is not a command history entry the checker can match.
    assert all(record.argv != ["rm", "-rf", "/"] for record in session.history)


def test_block_message_is_localized(session_factory, repository) -> None:
    english = session_factory(repository.lesson("filesystem_01"), locale="en")
    german = session_factory(repository.lesson("filesystem_01"), locale="de")
    en_message = english.run("rm -rf /").stderr
    de_message = german.run("rm -rf /").stderr
    assert en_message and de_message
    assert en_message != de_message


def test_warning_does_not_block(session_factory, repository) -> None:
    session = session_factory(repository.lesson("filesystem_01"))
    result = session.run("chmod 777 notes.txt")
    assert result.blocked is None
    assert result.warnings
    assert result.exit_code == 0


def test_fork_bomb_does_not_execute(session_factory, repository) -> None:
    session = session_factory(repository.lesson("filesystem_01"))
    result = session.run(":(){ :|:& };:")
    assert result.blocked is not None
    assert session.history == []
