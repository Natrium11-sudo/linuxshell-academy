"""pacman simulation: search, install, info, upgrade and removal."""

from __future__ import annotations


def pacman_session(repository, session_factory):
    return session_factory(repository.lesson("pacman_01"))


def test_install_adds_package(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    result = shell.run("pacman -S firefox --noconfirm")
    assert result.exit_code == 0
    assert "firefox" in shell.sim_state["pacman"]["installed"]


def test_install_unknown_package_fails(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    result = shell.run("pacman -S definitely-not-a-package --noconfirm")
    assert result.exit_code != 0
    assert "definitely-not-a-package" not in shell.sim_state["pacman"]["installed"]


def test_search_lists_matches(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    result = shell.run("pacman -Ss firefox")
    assert result.exit_code == 0
    assert "firefox" in result.stdout


def test_info_requires_installed_package(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    assert shell.run("pacman -Qi firefox").exit_code != 0
    shell.run("pacman -S firefox --noconfirm")
    info = shell.run("pacman -Qi firefox")
    assert info.exit_code == 0
    assert "firefox" in info.stdout


def test_remove_with_cleanup(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    shell.run("pacman -S firefox --noconfirm")
    assert shell.run("pacman -Rns firefox --noconfirm").exit_code == 0
    assert "firefox" not in shell.sim_state["pacman"]["installed"]


def test_full_upgrade_succeeds(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    assert shell.run("pacman -Syu --noconfirm").exit_code == 0


def test_aur_helpers_are_simulated(repository, session_factory) -> None:
    shell = pacman_session(repository, session_factory)
    for line in ("yay -S spotify", "paru -S telegram-desktop", "makepkg -si"):
        result = shell.run(line)
        assert result.exit_code == 0, line
        assert result.stdout, line
    assert "spotify" in shell.sim_state["pacman"]["installed"]


def test_pacman_never_touches_the_real_system(repository, session_factory) -> None:
    """The simulator only mutates ``sim_state``, never the VFS read-only roots."""
    shell = pacman_session(repository, session_factory)
    before = shell.vfs.snapshot()
    shell.run("pacman -Syu --noconfirm")
    assert shell.vfs.snapshot() == before
