"""Unit tests for every check type.

Checks read the sandbox state, so each test first produces that state with real
commands and then asks the check whether the goal is met.
"""

from __future__ import annotations

from linuxshell_academy.checker.checks import CHECK_TYPES, CheckContext


def session(repository, session_factory):
    return session_factory(repository.lesson("filesystem_01"))


def test_all_check_types_are_registered() -> None:
    assert set(CHECK_TYPES) == {
        "command_executed",
        "commands_in_order",
        "current_directory_is",
        "path_exists",
        "path_absent",
        "permissions_are",
        "file_contents",
        "listing_equals",
        "output_matches",
        "exit_code_is",
        "sim_state",
    }


def test_command_executed(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("pwd")
    ok, _, _ = CHECK_TYPES["command_executed"](CheckContext(shell, {"argv": ["pwd"]}))
    assert ok
    ok, reason, _ = CHECK_TYPES["command_executed"](CheckContext(shell, {"argv": ["ls"]}))
    assert not ok and reason == "not_found"


def test_command_executed_ignores_failed_commands(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("cd missing")
    ok, _, _ = CHECK_TYPES["command_executed"](CheckContext(shell, {"argv": ["cd", "missing"]}))
    assert not ok
    ok, _, _ = CHECK_TYPES["command_executed"](
        CheckContext(shell, {"argv": ["cd", "missing"], "ignore_exit_code": True})
    )
    assert ok


def test_commands_in_order(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("mkdir data")
    shell.run("cd data")
    ok, _, _ = CHECK_TYPES["commands_in_order"](
        CheckContext(shell, {"sequence": [["mkdir", "data"], ["cd", "data"]]})
    )
    assert ok


def test_current_directory(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("cd projects")
    ok, _, _ = CHECK_TYPES["current_directory_is"](CheckContext(shell, {"path": "/home/learner/projects"}))
    assert ok
    ok, reason, _ = CHECK_TYPES["current_directory_is"](CheckContext(shell, {"path": "/home/learner"}))
    assert not ok and reason == "mismatch"


def test_path_exists_kind_and_absent(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("mkdir reports")
    ok, _, _ = CHECK_TYPES["path_exists"](CheckContext(shell, {"path": "reports", "kind": "dir"}))
    assert ok
    ok, reason, _ = CHECK_TYPES["path_exists"](CheckContext(shell, {"path": "reports", "kind": "file"}))
    assert not ok and reason == "wrong_kind"
    ok, _, _ = CHECK_TYPES["path_absent"](CheckContext(shell, {"path": "reports/old.txt"}))
    assert ok


def test_path_exists_sees_symlink_itself(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.vfs.write("/home/learner/target.txt", "x")
    shell.run("ln -s target.txt link.txt")
    ok, _, _ = CHECK_TYPES["path_exists"](CheckContext(shell, {"path": "link.txt", "kind": "symlink"}))
    assert ok


def test_permissions_are(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.vfs.write("/home/learner/notes.txt", "x")
    shell.run("chmod 600 notes.txt")
    ok, _, _ = CHECK_TYPES["permissions_are"](
        CheckContext(shell, {"path": "notes.txt", "mode": "600", "owner": "learner"})
    )
    assert ok
    ok, reason, params = CHECK_TYPES["permissions_are"](
        CheckContext(shell, {"path": "notes.txt", "mode": "644"})
    )
    assert not ok and reason == "mode_mismatch" and params["found"] == "0600"


def test_file_contents_variants(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("echo hello > out.txt")
    assert CHECK_TYPES["file_contents"](CheckContext(shell, {"path": "out.txt", "equals": "hello\n"}))[0]
    assert CHECK_TYPES["file_contents"](CheckContext(shell, {"path": "out.txt", "contains": "ell"}))[0]
    assert CHECK_TYPES["file_contents"](CheckContext(shell, {"path": "out.txt", "regex": r"^h\w+$"}))[0]
    ok, reason, _ = CHECK_TYPES["file_contents"](CheckContext(shell, {"path": "missing.txt", "equals": "x"}))
    assert not ok and reason == "missing"


def test_listing_equals(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("mkdir reports")
    shell.run("touch reports/a.txt reports/b.txt")
    ok, _, _ = CHECK_TYPES["listing_equals"](
        CheckContext(shell, {"path": "reports", "entries": ["a.txt", "b.txt"]})
    )
    assert ok
    ok, reason, params = CHECK_TYPES["listing_equals"](
        CheckContext(shell, {"path": "reports", "entries": ["a.txt"]})
    )
    assert not ok and reason == "mismatch" and "b.txt" in params["extra"]


def test_output_matches_last_and_all(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("echo first")
    shell.run("echo second")
    assert CHECK_TYPES["output_matches"](CheckContext(shell, {"pattern": "^second$"}))[0]
    assert not CHECK_TYPES["output_matches"](CheckContext(shell, {"pattern": "^first$"}))[0]
    assert CHECK_TYPES["output_matches"](
        CheckContext(shell, {"pattern": "^first$", "scope": "all"})
    )[0]


def test_exit_code(repository, session_factory) -> None:
    shell = session(repository, session_factory)
    shell.run("cd missing")
    ok, _, _ = CHECK_TYPES["exit_code_is"](CheckContext(shell, {"value": 1}))
    assert ok
    shell.run("pwd")
    assert not CHECK_TYPES["exit_code_is"](CheckContext(shell, {"value": 1}))[0]


def test_sim_state(repository, session_factory) -> None:
    shell = session_factory(repository.lesson("pacman_01"))
    shell.run("pacman -S firefox --noconfirm")
    ok, _, _ = CHECK_TYPES["sim_state"](
        CheckContext(shell, {"area": "pacman", "field": "installed", "package": "firefox"})
    )
    assert ok
    ok, _, _ = CHECK_TYPES["sim_state"](
        CheckContext(
            shell,
            {"area": "pacman", "field": "installed", "package": "firefox", "value": False},
        )
    )
    assert not ok
