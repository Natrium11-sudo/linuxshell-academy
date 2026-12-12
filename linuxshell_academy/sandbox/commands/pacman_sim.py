"""Simulated package management.

Real ``pacman`` needs root and a network connection. This module implements a
small package database (repositories, versions, dependencies, install reasons,
cache) and reproduces the output shape of the commands taught in the lessons.
Nothing is downloaded; nothing outside the sandbox changes.
"""

from __future__ import annotations

from typing import Any

from .registry import CommandContext, CommandResult, command, split_options

_MB = 1024 * 1024


def _state(ctx: CommandContext) -> dict[str, Any]:
    state = ctx.session.sim_state.setdefault("pacman", {})
    state.setdefault("sync", {})
    state.setdefault("installed", {})
    state.setdefault("reasons", {})
    state.setdefault("db_synced", False)
    state.setdefault("partial_upgrade_risk", False)
    state.setdefault("cache_mb", 0)
    if not state["sync"] and "packages" in state:
        seeded_installed = state.get("installed_list") or state.get("installed") or []
        _seed(state, state["packages"], list(seeded_installed))
    return state


def _seed(state: dict[str, Any], packages: list[dict[str, Any]], installed: list[str]) -> None:
    sync: dict[str, Any] = {}
    for package in packages:
        name = str(package.get("name"))
        description = package.get("description")
        if description is None:
            # Lesson files usually spell the two languages out as
            # description_en / description_de.
            description = {
                "en": package.get("description_en", ""),
                "de": package.get("description_de", ""),
            }
        sync[name] = {
            "repo": package.get("repo", "extra"),
            "version": str(package.get("version", "1.0-1")),
            "description": description,
            "size_mb": float(package.get("size_mb", 1)),
            "depends": list(package.get("depends", [])),
        }
    state["sync"] = sync
    state["installed"] = {}
    state["reasons"] = {}
    for name in installed:
        if name in sync:
            state["installed"][name] = sync[name]["version"]
            state["reasons"][name] = "explicit"
        else:
            state["installed"][name] = "1.0-1"
            state["reasons"][name] = "explicit"


def _description(entry: dict[str, Any], locale: str) -> str:
    description = entry.get("description", "")
    if isinstance(description, dict):
        return str(description.get(locale) or description.get("en") or "")
    return str(description)


def _repo_label(state: dict[str, Any], name: str) -> str:
    entry = state["sync"].get(name)
    return f"{entry['repo']}/{name}" if entry else name


def _format_size(megabytes: float) -> str:
    return f"{megabytes:.2f} MiB"


def _install_order(state: dict[str, Any], names: list[str]) -> tuple[list[str], list[str]]:
    """Resolve dependencies into an install order (dependencies first)."""
    order: list[str] = []
    missing: list[str] = []
    seen: set[str] = set()

    def visit(name: str) -> None:
        if name in seen:
            return
        seen.add(name)
        entry = state["sync"].get(name)
        if entry is None:
            missing.append(name)
            return
        for dependency in entry.get("depends", []):
            if dependency not in state["installed"]:
                visit(dependency)
        order.append(name)

    for name in names:
        visit(name)
    return order, missing


@command("pacman")
def cmd_pacman(ctx: CommandContext) -> CommandResult:
    args = list(ctx.args)
    if not args:
        return CommandResult(
            stderr="usage: pacman <operation> [options] [targets]\n       -S -Q -R -Ss -Qi -Rns -Sc -Syu",
            exit_code=1,
        )
    _, flags, operands = split_options(args)
    state = _state(ctx)
    locale = ctx.session.locale

    # ---- sync
    if "S" in flags:
        if "s" in flags:
            return _search(ctx, state, " ".join(operands), locale)
        if "y" in flags:
            state["db_synced"] = True
            if "u" in flags:
                return _upgrade(ctx, state, locale)
            return CommandResult(stdout=":: Synchronising package databases...\n core is up to date\n extra is up to date")
        if "u" in flags:
            return _upgrade(ctx, state, locale)
        if "c" in flags:
            freed = float(state.get("cache_mb", 0))
            state["cache_mb"] = 0
            return CommandResult(stdout=f"removing unused packages from cache...\n{_format_size(freed)} freed")
        if not operands:
            return CommandResult(stderr="error: no targets specified (use -h for help)", exit_code=1)
        return _install(ctx, state, operands, locale)

    # ---- query
    if "Q" in flags:
        if "t" in flags and "d" in flags:
            return _orphans(ctx, state)
        if "i" in flags:
            if not operands:
                return CommandResult(stderr="error: no targets specified", exit_code=1)
            return _info(ctx, state, operands[0], locale)
        if operands:
            rows = []
            missing = False
            for name in operands:
                if name in state["installed"]:
                    rows.append(f"{name} {state['installed'][name]}")
                else:
                    missing = True
                    rows.append(f"error: package '{name}' was not found")
            return CommandResult(stdout="\n".join(rows), exit_code=1 if missing else 0)
        rows = [f"{name} {version}" for name, version in sorted(state["installed"].items())]
        return CommandResult(stdout="\n".join(rows))

    # ---- remove
    if "R" in flags:
        if not operands:
            return CommandResult(stderr="error: no targets specified", exit_code=1)
        return _remove(ctx, state, operands, cascade="s" in flags, force="d" in flags)

    return CommandResult(stderr="error: no operation specified (use -h for help)", exit_code=1)


def _search(ctx: CommandContext, state: dict[str, Any], term: str, locale: str) -> CommandResult:
    matches = []
    needle = term.lower()
    for name, entry in sorted(state["sync"].items()):
        description = _description(entry, locale)
        if not needle or needle in name.lower() or needle in description.lower():
            matches.append(f"{_repo_label(state, name)} {entry['version']}\n    {description}")
    if not matches:
        return CommandResult(stderr="error: no packages found", exit_code=1)
    return CommandResult(stdout="\n".join(matches))


def _install(ctx: CommandContext, state: dict[str, Any], names: list[str], locale: str) -> CommandResult:
    order, missing = _install_order(state, names)
    if missing:
        return CommandResult(
            stderr="\n".join(f"error: target not found: {name}" for name in missing), exit_code=1
        )
    to_install = [name for name in order if name not in state["installed"]]
    if not to_install:
        return CommandResult(stdout="warning: " + ", ".join(names) + " is up to date -- reinstalling")

    lines = ["resolving dependencies...", "looking for conflicting packages...", ""]
    for name in to_install:
        entry = state["sync"][name]
        lines.append(f"Packages ({len(to_install)}) {name}-{entry['version']}")
        break
    lines += ["", "Total Installed Size:  " + _format_size(sum(state["sync"][n]["size_mb"] for n in to_install)), ""]
    if state.get("db_synced") and not state.get("partial_upgrade_risk", False):
        lines.append(
            "warning: installing packages after refreshing the databases without a full "
            "upgrade can lead to a partial upgrade (run `pacman -Syu`)."
        )
        state["partial_upgrade_risk"] = True
    lines.append(":: Proceed with installation? [Y/n] (simulated: y)")
    for index, name in enumerate(to_install, start=1):
        state["installed"][name] = state["sync"][name]["version"]
        state["reasons"].setdefault(name, "explicit" if name in names else "dependency")
        state["cache_mb"] = float(state.get("cache_mb", 0)) + state["sync"][name]["size_mb"]
        lines.append(f"({index}/{len(to_install)}) installing {name}" + " " * 8 + "[######################] 100%")
    return CommandResult(stdout="\n".join(lines))


def _upgrade(ctx: CommandContext, state: dict[str, Any], locale: str) -> CommandResult:
    upgraded = []
    for name, version in list(state["installed"].items()):
        entry = state["sync"].get(name)
        if entry and entry["version"] != version:
            state["installed"][name] = entry["version"]
            upgraded.append(f"{name} {version} -> {entry['version']}")
    state["partial_upgrade_risk"] = False
    if not upgraded:
        return CommandResult(stdout=":: Starting full system upgrade...\n there is nothing to do")
    return CommandResult(
        stdout=":: Starting full system upgrade...\n" + "\n".join(upgraded) + "\n:: System upgraded (simulated)"
    )


def _info(ctx: CommandContext, state: dict[str, Any], name: str, locale: str) -> CommandResult:
    if name not in state["installed"]:
        return CommandResult(stderr=f"error: package '{name}' was not found", exit_code=1)
    entry = state["sync"].get(name, {})
    lines = [
        f"Name            : {name}",
        f"Version         : {state['installed'][name]}",
        f"Description     : {_description(entry, locale) if entry else 'unknown'}",
        "Architecture    : x86_64",
        f"Repository      : {entry.get('repo', 'local')}",
        f"Installed Size  : {_format_size(float(entry.get('size_mb', 0)))}",
        f"Depends On      : {'  '.join(entry.get('depends', [])) or 'None'}",
        f"Install Reason  : {state['reasons'].get(name, 'explicit').capitalize()}",
    ]
    return CommandResult(stdout="\n".join(lines))


def _dependents(state: dict[str, Any], name: str) -> list[str]:
    result = []
    for installed in state["installed"]:
        entry = state["sync"].get(installed, {})
        if name in entry.get("depends", []):
            result.append(installed)
    return result


def _remove(ctx: CommandContext, state: dict[str, Any], names: list[str], cascade: bool, force: bool) -> CommandResult:
    for name in names:
        if name not in state["installed"]:
            return CommandResult(stderr=f"error: target not found: {name}", exit_code=1)
        dependents = _dependents(state, name)
        if dependents and not force:
            return CommandResult(
                stderr=(
                    f"error: failed to prepare transaction (could not satisfy dependencies)\n"
                    f":: removing {name} breaks dependency '{name}' required by {dependents[0]}"
                ),
                exit_code=1,
            )
    removed: list[str] = []
    for name in names:
        if name in state["installed"]:
            state["installed"].pop(name)
            state["reasons"].pop(name, None)
            removed.append(name)
    if cascade:
        changed = True
        while changed:
            changed = False
            for installed in list(state["installed"]):
                if state["reasons"].get(installed) == "dependency" and not _dependents(state, installed):
                    state["installed"].pop(installed)
                    state["reasons"].pop(installed, None)
                    removed.append(installed)
                    changed = True
    return CommandResult(
        stdout="checking dependencies...\n\n"
        + "\n".join(f"removing {name}..." for name in removed)
        + f"\n\n(1/{max(1, len(removed))}) removing {removed[0] if removed else names[0]}     [######] 100%"
    )


def _orphans(ctx: CommandContext, state: dict[str, Any]) -> CommandResult:
    orphans = [
        name
        for name in state["installed"]
        if state["reasons"].get(name) == "dependency" and not _dependents(state, name)
    ]
    if not orphans:
        return CommandResult()
    return CommandResult(stdout="\n".join(f"{name} {state['installed'][name]}" for name in sorted(orphans)))


@command("yay", "paru")
def cmd_aur_helper(ctx: CommandContext) -> CommandResult:
    """AUR helper simulation: explains the risk, installs into the fake DB."""
    state = _state(ctx)
    args = list(ctx.args)
    if not args or args[0] != "-S":
        return CommandResult(
            stderr=f"{ctx.name}: only `{ctx.name} -S <package>` is simulated here.",
            exit_code=1,
        )
    names = [item for item in args[1:] if not item.startswith("-")]
    if not names:
        return ctx.fail("sandbox.errors.missing_operand", cmd=ctx.name)
    name = names[0]
    if name not in state["sync"]:
        # AUR packages are unknown to the sync databases: simulate a build.
        state["installed"][name] = "aur-1.0-1"
        state["reasons"][name] = "explicit"
        return CommandResult(
            stdout=(
                f":: Searching AUR for {name}...\n"
                f":: Found {name} in the AUR\n"
                ":: WARNING: AUR packages are user-submitted. Read the PKGBUILD before building.\n"
                f"==> Making package: {name}\n==> Finished making: {name} (simulated)\n"
                f"==> Installing package {name} (simulated)"
            )
        )
    order, missing = _install_order(state, [name])
    if missing:
        return CommandResult(stderr="\n".join(f"error: target not found: {item}" for item in missing), exit_code=1)
    for package in order:
        if package not in state["installed"]:
            state["installed"][package] = state["sync"][package]["version"]
            state["reasons"].setdefault(package, "explicit" if package == name else "dependency")
    return CommandResult(stdout=f"installing {name} from the repositories (simulated)")


@command("makepkg")
def cmd_makepkg(ctx: CommandContext) -> CommandResult:
    session = ctx.session
    flags = [arg for arg in ctx.args if arg.startswith("-")]
    if session.vfs.uid == 0:
        return CommandResult(
            stderr="==> ERROR: Running makepkg as root is not allowed as it can cause permanent damage to your system.",
            exit_code=1,
        )
    if "-si" in flags or {"-s", "-i"} <= set(flags):
        return CommandResult(
            stdout=(
                "==> Making package: example (simulated)\n"
                "==> Checking runtime dependencies...\n"
                "==> Retrieving sources...\n"
                "==> Building package...\n"
                "==> Installing package example with pacman -U (simulated)"
            )
        )
    return CommandResult(stdout="==> Making package (simulated). Use `makepkg -si` to build and install.")
