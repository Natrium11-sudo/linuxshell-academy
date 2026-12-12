"""Simulated package management for Fedora (dnf) and Ubuntu (apt).

Both managers work on the shared sandbox package store
(``sim_state["packages"]``), which a lesson seeds through its
``environment.packages`` block. The output imitates the real tools closely
enough for the lessons; nothing is downloaded and nothing touches the real
system.
"""

from __future__ import annotations

from typing import Any

from .pacman_sim import _dependents, _description, _install_order, _seed
from .registry import CommandContext, CommandResult, command, split_options

RULE = "=" * 80

REPO_NAMES = {
    "fedora": "Fedora Linux 41 - x86_64",
    "updates": "Fedora Linux 41 - x86_64 - Updates",
    "noble": "Ubuntu 24.04 LTS (Noble Numbat)",
    "noble-updates": "Ubuntu 24.04 LTS - Updates",
    "noble-security": "Ubuntu 24.04 LTS - Security",
}

METADATA_CHECK = "Last metadata expiration check: 0:12:31 ago on Fri 12 Dec 2026."


# --------------------------------------------------------------------- helpers
def _state(ctx: CommandContext) -> dict[str, Any]:
    """Return the shared package store, seeded from the lesson environment."""
    state = ctx.session.sim_state.setdefault("packages", {})
    state.setdefault("sync", {})
    state.setdefault("installed", {})
    state.setdefault("reasons", {})
    state.setdefault("db_synced", False)
    if not state["sync"]:
        catalog = state.get("packages")
        if not catalog:
            catalog = (ctx.session.sim_state.get("pacman") or {}).get("packages")
        installed = state.get("installed")
        if catalog:
            seeded = [str(name) for name in installed] if isinstance(installed, list) else []
            _seed(state, [dict(item) for item in catalog], seeded)
    if not isinstance(state["installed"], dict):
        state["installed"] = {}
    return state


def _split_version(version: str) -> tuple[str, str]:
    """Split an RPM version into ``(version, release)`` for ``dnf info``."""
    if "-" in version:
        base, _, release = version.rpartition("-")
        return base, release
    return version, "1"


def _dnf_size(megabytes: float) -> str:
    if megabytes >= 1024:
        return f"{megabytes / 1024:.1f} G"
    return f"{megabytes:.0f} M"


def _apt_size(megabytes: float) -> str:
    if megabytes >= 1024:
        return f"{megabytes / 1024:.2f} GB"
    if megabytes >= 1:
        return f"{megabytes:.1f} MB"
    return f"{megabytes * 1024:.0f} kB"


def _repos(state: dict[str, Any]) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for item in state.get("repos") or []:
        if isinstance(item, dict):
            repo_id = str(item.get("id") or item.get("name") or "")
            entries.append((repo_id, str(item.get("name") or REPO_NAMES.get(repo_id, repo_id))))
        else:
            repo_id = str(item)
            entries.append((repo_id, REPO_NAMES.get(repo_id, repo_id)))
    return entries


def _already_installed(state: dict[str, Any], names: list[str]) -> bool:
    return all(name in state["installed"] for name in names)


# ------------------------------------------------------------------------- dnf
@command("dnf")
def cmd_dnf(ctx: CommandContext) -> CommandResult:
    args = list(ctx.args)
    if not args:
        return CommandResult(
            stderr=(
                "usage: dnf <command> [options] [<package>...]\n"
                "       search install info list remove upgrade repolist clean"
            ),
            exit_code=1,
        )
    _, _flags, operands = split_options(args)
    if not operands:
        return CommandResult(stderr="Error: no command given", exit_code=1)
    action, targets = operands[0], operands[1:]
    state = _state(ctx)
    locale = ctx.session.locale

    if action == "search":
        return _dnf_search(state, " ".join(targets), locale)
    if action == "info":
        return _dnf_info(state, targets, locale)
    if action == "install":
        return _dnf_install(state, targets, locale)
    if action in {"remove", "erase"}:
        return _dnf_remove(state, targets)
    if action == "list":
        return _dnf_list(state, targets)
    if action == "repolist":
        return _dnf_repolist(state)
    if action in {"upgrade", "update"}:
        return _dnf_upgrade(state)
    if action == "check-update":
        return _dnf_check_update(state)
    if action == "clean":
        return CommandResult(stdout="0 files removed")
    return CommandResult(stderr=f"error: unknown command: {action}", exit_code=1)


def _dnf_search(state: dict[str, Any], term: str, locale: str) -> CommandResult:
    needle = term.strip().lower()
    if not needle:
        return CommandResult(stderr="Error: No search term given", exit_code=1)
    rows = []
    for name, entry in sorted(state["sync"].items()):
        description = _description(entry, locale)
        if needle in name.lower() or needle in description.lower():
            rows.append(f"{name}.{entry.get('arch', 'x86_64')} : {description}")
    if not rows:
        return CommandResult(stdout=f"{METADATA_CHECK}\nNo matches found for: {term}")
    return CommandResult(stdout=METADATA_CHECK + "\n" + "\n".join(rows))


def _dnf_info(state: dict[str, Any], terms: list[str], locale: str) -> CommandResult:
    if not terms:
        return CommandResult(stderr="Error: No packages given", exit_code=1)
    blocks: list[str] = []
    for name in terms:
        entry = state["sync"].get(name)
        installed = name in state["installed"]
        if entry is None and not installed:
            return CommandResult(
                stderr=f"No match for argument: {name}\nError: Unable to find a match: {name}",
                exit_code=1,
            )
        entry = entry or {}
        version = str(entry.get("version") or state["installed"].get(name, "1.0-1"))
        base, release = _split_version(version)
        size = _dnf_size(float(entry.get("size_mb", 0)))
        description = _description(entry, locale)
        block = [
            "Installed Packages" if installed else "Available Packages",
            f"Name         : {name}",
            f"Version      : {base}",
            f"Release      : {release}",
            "Architecture : x86_64",
            f"Size         : {size}",
            f"Source       : {name}-{version}.src.rpm",
            f"Repository   : {'@System' if installed else entry.get('repo', 'fedora')}",
        ]
        if installed and entry.get("repo"):
            block.append(f"From repo    : {entry['repo']}")
        block += [
            f"Summary      : {description}",
            "License      : MPL-2.0 and others",
            "Description  :",
            f"             {description}",
        ]
        blocks.append("\n".join(block))
    return CommandResult(stdout="\n".join(blocks))


def _dnf_install(state: dict[str, Any], names: list[str], locale: str) -> CommandResult:
    if not names:
        return CommandResult(stderr="error: Need a package to install", exit_code=1)
    order, missing = _install_order(state, names)
    if missing:
        return CommandResult(
            stderr="\n".join(f"No match for argument: {name}" for name in missing)
            + f"\nError: Unable to find a match: {' '.join(missing)}",
            exit_code=1,
        )
    to_install = [name for name in order if name not in state["installed"]]
    if not to_install:
        return CommandResult(
            stdout=(
                f"Package {names[0]}-{state['installed'][names[0]]} is already installed.\n"
                "Dependencies resolved.\nNothing to do.\nComplete!"
            )
        )
    total = sum(float(state["sync"][name]["size_mb"]) for name in to_install)
    lines = [
        "Dependencies resolved.",
        RULE,
        f" {'Package':<22}{'Arch':<9}{'Version':<24}{'Repository':<18}{'Size'}",
        RULE,
    ]
    explicit = [name for name in to_install if name in names]
    dependencies = [name for name in to_install if name not in names]
    if dependencies:
        lines.append("Installing dependencies:")
        for name in dependencies:
            entry = state["sync"][name]
            lines.append(
                f" {name:<22}{'x86_64':<9}{entry['version']:<24}{entry.get('repo', 'fedora'):<18}"
                f"{_dnf_size(float(entry['size_mb']))}"
            )
    lines.append("Installing:")
    for name in explicit:
        entry = state["sync"][name]
        lines.append(
            f" {name:<22}{'x86_64':<9}{entry['version']:<24}{entry.get('repo', 'fedora'):<18}"
            f"{_dnf_size(float(entry['size_mb']))}"
        )
    lines += [
        "",
        "Transaction Summary",
        RULE,
        f"Install  {len(to_install)} Package{'s' if len(to_install) != 1 else ''}",
        "",
        f"Total download size: {_dnf_size(total)}",
        f"Installed size: {_dnf_size(total)}",
        "Is this ok [y/N]: y",
        "Downloading Packages:",
        f"Total                                    6.1 MB/s | {_dnf_size(total)}  00:39",
        "Running transaction",
        "  Preparing        :                                                        1/1",
    ]
    for index, name in enumerate(to_install, start=1):
        entry = state["sync"][name]
        lines.append(f"  Installing       : {name}-{entry['version']}.x86_64".ljust(78) + f"{index}/{len(to_install)}")
    lines += [
        "",
        "Installed:",
        *[f"  {name}-{state['sync'][name]['version']}.x86_64" for name in to_install],
        "",
        "Complete!",
    ]
    for name in to_install:
        state["installed"][name] = state["sync"][name]["version"]
        state["reasons"].setdefault(name, "explicit" if name in names else "dependency")
    return CommandResult(stdout="\n".join(lines))


def _dnf_remove(state: dict[str, Any], names: list[str]) -> CommandResult:
    if not names:
        return CommandResult(stderr="error: Need a package to remove", exit_code=1)
    for name in names:
        if name not in state["installed"]:
            return CommandResult(stderr=f"No match for argument: {name}\nError: No packages marked for removal", exit_code=1)
        dependents = _dependents(state, name)
        if dependents:
            return CommandResult(
                stderr=f'Error: Trying to remove "{name}", which is required by "{dependents[0]}".',
                exit_code=1,
            )
    removed = []
    for name in names:
        removed.append((name, state["installed"].pop(name)))
        state["reasons"].pop(name, None)
    lines = [
        "Dependencies resolved.",
        RULE,
        f" {'Package':<22}{'Arch':<9}{'Version':<24}{'Repository':<18}{'Size'}",
        RULE,
        "Removing:",
    ]
    for name, version in removed:
        lines.append(f" {name:<22}{'x86_64':<9}{version:<24}{'@System':<18}{'240 M'}")
    lines += [
        "",
        "Transaction Summary",
        RULE,
        f"Remove  {len(removed)} Package{'s' if len(removed) != 1 else ''}",
        "",
        "Is this ok [y/N]: y",
        "Running transaction",
        "  Preparing        :                                                        1/1",
    ]
    for index, (name, version) in enumerate(removed, start=1):
        lines.append(f"  Erasing          : {name}-{version}.x86_64".ljust(78) + f"{index}/{len(removed)}")
    lines += ["", "Removed:", *[f"  {name}-{version}.x86_64" for name, version in removed], "", "Complete!"]
    return CommandResult(stdout="\n".join(lines))


def _dnf_list(state: dict[str, Any], targets: list[str]) -> CommandResult:
    mode = "all"
    packages = list(targets)
    if packages and packages[0] in {"installed", "available", "all"}:
        mode = packages[0]
        packages = packages[1:]
    if mode == "available":
        names = sorted(name for name in state["sync"] if name not in state["installed"])
        header = "Available Packages"
    else:
        names = sorted(state["installed"])
        header = "Installed Packages"
    if packages:
        names = [name for name in names if name in packages]
    if not names:
        return CommandResult(stderr="Error: No matching Packages to list", exit_code=1)
    rows = [header]
    for name in names:
        version = state["installed"].get(name) or state["sync"][name]["version"]
        repo = state["sync"].get(name, {}).get("repo", "fedora")
        rows.append(f"{name}.x86_64{'':<20}{version:<26}@{repo}")
    return CommandResult(stdout="\n".join(rows))


def _dnf_repolist(state: dict[str, Any]) -> CommandResult:
    rows = [f"{'repo id':<28}{'repo name'}"]
    rows += [f"{repo_id:<28}{name}" for repo_id, name in _repos(state)]
    return CommandResult(stdout="\n".join(rows))


def _dnf_upgrade(state: dict[str, Any]) -> CommandResult:
    upgraded = []
    for name, version in list(state["installed"].items()):
        entry = state["sync"].get(name)
        if entry and entry["version"] != version:
            state["installed"][name] = entry["version"]
            upgraded.append(f"  {name}.x86_64  {version} -> {entry['version']}")
    state["db_synced"] = True
    if not upgraded:
        return CommandResult(stdout="Dependencies resolved.\nNothing to do.\nComplete!")
    return CommandResult(
        stdout="Dependencies resolved.\n"
        + RULE
        + "\n Package  Arch  Version  Repository  Size\n"
        + RULE
        + "\nUpgrading:\n"
        + "\n".join(upgraded)
        + "\n\nTransaction Summary\n"
        + RULE
        + f"\nUpgrade  {len(upgraded)} Package{'s' if len(upgraded) != 1 else ''}\n\n"
        + "Is this ok [y/N]: y\nComplete!"
    )


def _dnf_check_update(state: dict[str, Any]) -> CommandResult:
    rows = []
    for name, version in sorted(state["installed"].items()):
        entry = state["sync"].get(name)
        if entry and entry["version"] != version:
            rows.append(f"{name}.x86_64{'':<8}{entry['version']:<26}{entry.get('repo', 'updates')}")
    if not rows:
        return CommandResult()
    return CommandResult(stdout=METADATA_CHECK + "\n" + "\n".join(rows))


# ------------------------------------------------------------------------- apt
@command("apt", "apt-get")
def cmd_apt(ctx: CommandContext) -> CommandResult:
    args = list(ctx.args)
    if not args:
        return CommandResult(
            stderr=(
                "usage: apt <command> [options] [<package>...]\n"
                "       update upgrade install remove purge search show list"
            ),
            exit_code=1,
        )
    _, flags, operands = split_options(args)
    if not operands:
        return CommandResult(stderr="E: no command given", exit_code=1)
    action, targets = operands[0], operands[1:]
    state = _state(ctx)
    locale = ctx.session.locale

    if action == "update":
        return _apt_update(state)
    if action == "upgrade":
        return _apt_upgrade(state)
    if action == "search":
        return _apt_search(state, " ".join(targets), locale)
    if action == "show":
        return _apt_show(state, targets, locale)
    if action == "install":
        return _apt_install(state, targets)
    if action in {"remove", "purge"}:
        return _apt_remove(state, targets, purge=action == "purge")
    if action == "list":
        installed_only = bool(flags.get("installed"))
        return _apt_list(state, targets, installed_only=installed_only)
    if action == "autoremove":
        return CommandResult(stdout="Reading package lists... Done\n0 upgraded, 0 newly installed, 0 to remove.")
    if action == "clean":
        return CommandResult()
    return CommandResult(stderr=f"E: Invalid operation {action}", exit_code=100)


def _apt_update(state: dict[str, Any]) -> CommandResult:
    state["db_synced"] = True
    return CommandResult(
        stdout="\n".join(
            [
                "Hit:1 http://archive.ubuntu.com/ubuntu noble InRelease",
                "Get:2 http://archive.ubuntu.com/ubuntu noble-updates InRelease [126 kB]",
                "Get:3 http://security.ubuntu.com/ubuntu noble-security InRelease [126 kB]",
                "Fetched 252 kB in 1s (252 kB/s)",
                "Reading package lists... Done",
                "Building dependency tree... Done",
                "Reading state information... Done",
                "All packages are up to date.",
            ]
        )
    )


def _apt_upgrade(state: dict[str, Any]) -> CommandResult:
    upgraded = []
    for name, version in list(state["installed"].items()):
        entry = state["sync"].get(name)
        if entry and entry["version"] != version:
            state["installed"][name] = entry["version"]
            upgraded.append((name, version, entry["version"]))
    lines = [
        "Reading package lists... Done",
        "Building dependency tree... Done",
        "Reading state information... Done",
        "Calculating upgrade... Done",
    ]
    if not upgraded:
        lines.append("0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.")
        return CommandResult(stdout="\n".join(lines))
    lines.append("The following packages will be upgraded:")
    lines.append("  " + " ".join(name for name, _old, _new in upgraded))
    lines.append(
        f"{len(upgraded)} upgraded, 0 newly installed, 0 to remove and 0 not upgraded."
    )
    for name, _old, new in upgraded:
        lines.append(f"Setting up {name} ({new}) ...")
    return CommandResult(stdout="\n".join(lines))


def _apt_search(state: dict[str, Any], term: str, locale: str) -> CommandResult:
    needle = term.strip().lower()
    if not needle:
        return CommandResult(stderr="E: You must give at least one search pattern", exit_code=100)
    rows = []
    for name, entry in sorted(state["sync"].items()):
        description = _description(entry, locale)
        if needle in name.lower() or needle in description.lower():
            repo = entry.get("repo", "noble")
            rows.append(f"{name}/{repo} {entry['version']} amd64\n  {description}")
    lines = ["Sorting... Done", "Full Text Search... Done", *rows]
    return CommandResult(stdout="\n".join(lines))


def _apt_show(state: dict[str, Any], terms: list[str], locale: str) -> CommandResult:
    if not terms:
        return CommandResult(stderr="E: No packages given", exit_code=100)
    blocks: list[str] = []
    for name in terms:
        entry = state["sync"].get(name)
        installed = name in state["installed"]
        if entry is None and not installed:
            return CommandResult(stderr="E: No packages found", exit_code=100)
        entry = entry or {}
        version = str(state["installed"].get(name) or entry.get("version", "1.0"))
        description = _description(entry, locale)
        size = float(entry.get("size_mb", 0))
        block = [
            f"Package: {name}",
            f"Version: {version}",
            "Priority: optional",
            "Section: web",
            "Origin: Ubuntu",
            "Maintainer: Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>",
            f"Installed-Size: {int(size * 1024)}",
            f"Depends: {', '.join(entry.get('depends', [])) or 'libc6'}",
            f"APT-Sources: http://archive.ubuntu.com/ubuntu {entry.get('repo', 'noble')}/main amd64 Packages",
            f"Description: {description}",
            f" {description}",
        ]
        if installed:
            block.insert(2, "APT-Manual-Installed: yes")
            block.append(f"Installed: {version}")
        blocks.append("\n".join(block))
    return CommandResult(stdout="\n\n".join(blocks))


def _apt_install(state: dict[str, Any], names: list[str]) -> CommandResult:
    if not names:
        return CommandResult(stderr="E: no packages to install", exit_code=100)
    order, missing = _install_order(state, names)
    if missing:
        return CommandResult(
            stderr="\n".join(
                [
                    "Reading package lists... Done",
                    "Building dependency tree... Done",
                    "Reading state information... Done",
                    *[f"E: Unable to locate package {name}" for name in missing],
                ]
            ),
            exit_code=100,
        )
    to_install = [name for name in order if name not in state["installed"]]
    if not to_install:
        first = names[0]
        return CommandResult(
            stdout=(
                f"{first} is already the newest version ({state['installed'].get(first, '1.0')}).\n"
                "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded."
            )
        )
    total = sum(float(state["sync"][name]["size_mb"]) for name in to_install)
    lines = [
        "Reading package lists... Done",
        "Building dependency tree... Done",
        "Reading state information... Done",
        "The following NEW packages will be installed:",
        "  " + " ".join(to_install),
        f"0 upgraded, {len(to_install)} newly installed, 0 to remove and 0 not upgraded.",
        f"Need to get {_apt_size(total)} of archives.",
        f"After this operation, {_apt_size(total)} of additional disk space will be used.",
    ]
    for index, name in enumerate(to_install, start=1):
        entry = state["sync"][name]
        repo = entry.get("repo", "noble")
        lines.append(
            f"Get:{index} http://archive.ubuntu.com/ubuntu {repo}/main amd64 {name} amd64 "
            f"{entry['version']} [{_apt_size(float(entry['size_mb']))}]"
        )
    lines += [
        f"Fetched {_apt_size(total)} in 1s (62.1 MB/s)",
        '(Reading database ... 184320 files and directories currently installed.)',
    ]
    for name in to_install:
        entry = state["sync"][name]
        lines.append(f"Selecting previously unselected package {name}.")
        lines.append(f"Preparing to unpack .../{name}_{entry['version']}_amd64.deb ...")
        lines.append(f"Unpacking {name} ({entry['version']}) ...")
        lines.append(f"Setting up {name} ({entry['version']}) ...")
    lines.append("Processing triggers for hicolor-icon-theme (0.17-2) ...")
    for name in to_install:
        state["installed"][name] = state["sync"][name]["version"]
        state["reasons"].setdefault(name, "explicit" if name in names else "dependency")
    return CommandResult(stdout="\n".join(lines))


def _apt_removal_set(state: dict[str, Any], names: list[str]) -> list[str]:
    removal: list[str] = []
    pending = list(names)
    while pending:
        name = pending.pop()
        if name in removal or name not in state["installed"]:
            continue
        removal.append(name)
        pending.extend(dependent for dependent in _dependents(state, name) if dependent not in removal)
    return removal


def _apt_remove(state: dict[str, Any], names: list[str], *, purge: bool) -> CommandResult:
    if not names:
        return CommandResult(stderr="E: no packages to remove", exit_code=100)
    removal = _apt_removal_set(state, names)
    if not removal:
        return CommandResult(
            stdout="\n".join(
                f"Package '{name}' is not installed, so not removed" for name in names
            )
        )
    lines = [
        "Reading package lists... Done",
        "Building dependency tree... Done",
        "Reading state information... Done",
        "The following packages will be REMOVED:",
        "  " + " ".join(removal),
        f"0 upgraded, 0 newly installed, {len(removal)} to remove and 0 not upgraded.",
    ]
    for name in removal:
        state["installed"].pop(name)
        state["reasons"].pop(name, None)
    lines.append('(Reading database ... 184320 files and directories currently installed.)')
    for name in removal:
        if purge:
            lines.append(f"Purging configuration files for {name} ...")
        lines.append(f"Removing {name} ...")
    return CommandResult(stdout="\n".join(lines))


def _apt_list(state: dict[str, Any], targets: list[str], *, installed_only: bool) -> CommandResult:
    lines = ["Listing... Done"]
    names = sorted(state["installed"]) if installed_only else sorted(state["sync"])
    if targets:
        names = [name for name in names if name in targets]
    for name in names:
        installed = name in state["installed"]
        if installed_only and not installed:
            continue
        entry = state["sync"].get(name, {})
        version = state["installed"].get(name) or entry.get("version", "1.0")
        repo = entry.get("repo", "noble")
        marker = ",now" if installed else ""
        suffix = " [installed]" if installed else ""
        lines.append(f"{name}/{repo}{marker} {version} amd64{suffix}")
    return CommandResult(stdout="\n".join(lines))
