"""dnf and apt simulations: search, install, info and removal."""

from __future__ import annotations


def test_dnf_install_and_remove(repository, session_factory) -> None:
    shell = session_factory(repository.lesson("dnf_01"))
    assert shell.run("dnf search firefox").exit_code == 0
    assert "firefox.x86_64" in shell.run("dnf search firefox").stdout
    assert shell.run("dnf install -y firefox").exit_code == 0
    assert "firefox" in shell.sim_state["packages"]["installed"]
    assert shell.run("dnf info firefox").stdout.count("Version") == 1
    assert shell.run("dnf remove -y firefox").exit_code == 0
    assert "firefox" not in shell.sim_state["packages"]["installed"]


def test_apt_update_install_and_show(repository, session_factory) -> None:
    shell = session_factory(repository.lesson("apt_01"))
    assert "up to date" in shell.run("apt update").stdout
    assert "firefox/noble-updates" in shell.run("apt search firefox").stdout
    assert shell.run("apt install -y firefox").exit_code == 0
    assert "firefox" in shell.sim_state["packages"]["installed"]
    assert "Version: 133" in shell.run("apt show firefox").stdout
    assert shell.run("apt purge firefox").exit_code == 0
    assert "firefox" not in shell.sim_state["packages"]["installed"]


def test_unknown_packages_fail(repository, session_factory) -> None:
    shell = session_factory(repository.lesson("dnf_01"))
    assert shell.run("dnf install -y definitely-not-a-package").exit_code != 0
    assert shell.run("apt install -y definitely-not-a-package").exit_code != 0
    assert "definitely-not-a-package" not in shell.sim_state["packages"]["installed"]
