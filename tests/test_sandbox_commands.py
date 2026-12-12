"""Command behaviour against the sandbox state (not against typed strings)."""

from __future__ import annotations

from linuxshell_academy.content.models import Lesson
from linuxshell_academy.sandbox.session import SandboxSession


def session_for(session_factory, repository, lesson_id: str = "filesystem_01") -> SandboxSession:
    lesson: Lesson = repository.lesson(lesson_id)
    return session_factory(lesson)


def test_pwd_and_cd(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    assert session.run("pwd").stdout.strip() == "/home/learner"
    session.run("cd projects")
    assert session.cwd == "/home/learner/projects"
    assert session.run("pwd").stdout.strip() == "/home/learner/projects"


def test_cd_missing_directory_fails(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    before = session.cwd
    result = session.run("cd nowhere")
    assert result.exit_code != 0
    assert session.cwd == before


def test_ls_long_format_contains_mode(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.write("/home/learner/notes.txt", "x")
    session.vfs.chmod("/home/learner/notes.txt", 0o600)
    result = session.run("ls -l notes.txt")
    assert result.exit_code == 0
    assert "-rw-------" in result.stdout


def test_mkdir_touch_and_rm(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    assert session.run("mkdir -p work/tmp").exit_code == 0
    assert session.vfs.is_dir("/home/learner/work/tmp")
    assert session.run("touch work/tmp/a.txt").exit_code == 0
    assert session.vfs.is_file("/home/learner/work/tmp/a.txt")
    assert session.run("rm work/tmp/a.txt").exit_code == 0
    assert not session.vfs.exists("/home/learner/work/tmp/a.txt")


def test_rm_directory_without_r_fails(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.run("mkdir data")
    result = session.run("rm data")
    assert result.exit_code != 0
    assert session.vfs.is_dir("/home/learner/data")


def test_cp_and_mv(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.write("/home/learner/a.txt", "content\n")
    assert session.run("cp a.txt b.txt").exit_code == 0
    assert session.vfs.read("/home/learner/b.txt") == "content\n"
    assert session.run("mv b.txt c.txt").exit_code == 0
    assert not session.vfs.exists("/home/learner/b.txt")
    assert session.vfs.read("/home/learner/c.txt") == "content\n"


def test_chmod_symbolic_and_octal(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.write("/home/learner/deploy.sh", "#!/bin/sh\n")
    session.run("chmod u+x deploy.sh")
    assert session.vfs.get("/home/learner/deploy.sh").mode & 0o777 == 0o744
    session.run("chmod 600 deploy.sh")
    assert session.vfs.get("/home/learner/deploy.sh").mode & 0o777 == 0o600


def test_chown_as_learner_is_refused(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.write("/home/learner/x.txt", "x")
    result = session.run("chown root x.txt")
    assert result.exit_code != 0
    assert session.vfs.get("/home/learner/x.txt").uid == 1000


def test_grep_and_wc_filters(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.write("/home/learner/log.txt", "error one\ninfo\nerror two\n")
    assert session.run("grep error log.txt").stdout.count("error") == 2
    assert session.run("wc -l log.txt").stdout.split()[0] == "3"


def test_find_by_name(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    session.vfs.mkdir("/home/learner/projects/deep", parents=True)
    session.vfs.write("/home/learner/projects/deep/app.py", "x")
    result = session.run("find . -name '*.py'")
    assert "app.py" in result.stdout


def test_man_and_whatis_are_english_in_both_locales(session_factory, repository) -> None:
    for locale in ("en", "de"):
        session = session_factory(repository.lesson("filesystem_01"), locale=locale)
        manual = session.run("man ls").stdout
        assert "NAME" in manual and "DESCRIPTION" in manual
        assert "listet" not in manual  # man pages are not localized
        assert "ls" in session.run("whatis ls").stdout


def test_man_unknown_command_fails(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    result = session.run("man definitely-not-a-command")
    assert result.exit_code != 0
    assert result.stderr


def test_completion_offers_entries_and_commands(session_factory, repository) -> None:
    session = session_for(session_factory, repository)
    candidates = session.complete("cd pro")
    assert any(candidate.rstrip("/ ") == "projects" for candidate in candidates)
    assert session.complete("mkd")


def test_sim_state_pacman_install_and_remove(session_factory, repository) -> None:
    session = session_for(session_factory, repository, "pacman_01")
    assert session.run("pacman -Ss firefox").exit_code == 0
    assert session.run("pacman -S firefox --noconfirm").exit_code == 0
    assert "firefox" in session.sim_state["pacman"]["installed"]
    assert "firefox" in session.run("pacman -Qi firefox").stdout
    assert session.run("pacman -Rns firefox --noconfirm").exit_code == 0
    assert "firefox" not in session.sim_state["pacman"]["installed"]
