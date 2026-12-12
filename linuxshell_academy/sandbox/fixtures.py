"""Build a VFS from declarative YAML fixtures.

A fixture describes a starting tree::

    cwd: /home/learner
    readonly_roots: [/usr, /etc]
    entries:
      - {path: /home/learner, kind: dir, mode: "0755", owner: learner}
      - {path: /home/learner/notes.txt, kind: file, content: "hi\\n", mode: "0644"}

Fixtures may extend another fixture with ``base: <name>``. Lesson environments
always extend a base fixture, so the simulated system tree stays consistent.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .vfs import DEFAULT_GID, DEFAULT_UID, VFS, Node

OWNERS = {"root": 0, "learner": DEFAULT_UID}

MAX_BASE_DEPTH = 8


class FixtureError(ValueError):
    """Raised for malformed fixture files."""


@dataclass(frozen=True)
class FixtureEntry:
    path: str
    kind: str = "file"
    mode: int = 0o644
    uid: int = DEFAULT_UID
    gid: int = DEFAULT_GID
    content: str = ""
    target: str | None = None


@dataclass
class Fixture:
    """A resolved fixture chain."""

    cwd: str = "/home/learner"
    readonly_roots: tuple[str, ...] = ()
    entries: list[FixtureEntry] = field(default_factory=list)
    pacman: dict[str, Any] | None = None
    packages: dict[str, Any] | None = None
    services: list[dict[str, Any]] = field(default_factory=list)
    system: dict[str, Any] = field(default_factory=dict)


def _parse_mode(value: Any, *, where: str) -> int:
    if value is None:
        return 0o644
    if isinstance(value, int):
        # YAML may read 0644 as decimal 644; treat plausible values as octal.
        text = f"{value:o}" if value < 0o1000 else str(value)
    else:
        text = str(value).strip()
    try:
        return int(text, 8)
    except ValueError as exc:
        raise FixtureError(f"{where}: invalid mode {value!r}") from exc


def _parse_owner(value: Any) -> tuple[int, int]:
    if value is None:
        return DEFAULT_UID, DEFAULT_GID
    if isinstance(value, int):
        return value, value
    name = str(value)
    if name not in OWNERS:
        raise FixtureError(f"unknown owner {name!r}")
    uid = OWNERS[name]
    return uid, uid


def _parse_entry(raw: Mapping[str, Any], *, where: str) -> FixtureEntry:
    if "path" not in raw:
        raise FixtureError(f"{where}: entry without 'path'")
    uid, gid = _parse_owner(raw.get("owner"))
    if "uid" in raw:
        uid = int(raw["uid"])
    if "gid" in raw:
        gid = int(raw["gid"])
    kind = str(raw.get("kind", "file"))
    if kind not in {"file", "dir", "symlink"}:
        raise FixtureError(f"{where}: unknown kind {kind!r}")
    return FixtureEntry(
        path=str(raw["path"]).rstrip("/") or "/",
        kind=kind,
        mode=_parse_mode(raw.get("mode", "0755" if kind == "dir" else "0644"), where=where),
        uid=uid,
        gid=gid,
        content=str(raw.get("content", "")),
        target=raw.get("target"),
    )


def load_fixture(data_dir: Path, name: str, _depth: int = 0) -> Fixture:
    """Load ``data/fixtures/<name>.yaml`` including its ``base`` chain."""
    if _depth > MAX_BASE_DEPTH:
        raise FixtureError(f"fixture base chain too deep at {name!r}")
    path = data_dir / "fixtures" / f"{name}.yaml"
    if not path.is_file():
        raise FixtureError(f"fixture not found: {name}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise FixtureError(f"{name}: invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise FixtureError(f"{name}: top level must be a mapping")

    fixture = Fixture(
        cwd=str(raw.get("cwd", "/home/learner")),
        readonly_roots=tuple(str(item) for item in raw.get("readonly_roots", [])),
        pacman=raw.get("pacman"),
        packages=raw.get("packages"),
        services=list(raw.get("services", [])),
        system=dict(raw.get("system", {})),
    )
    base = raw.get("base")
    if base:
        parent = load_fixture(data_dir, str(base), _depth + 1)
        fixture.cwd = parent.cwd if "cwd" not in raw else fixture.cwd
        fixture.readonly_roots = fixture.readonly_roots or parent.readonly_roots
        fixture.entries.extend(parent.entries)
        fixture.pacman = fixture.pacman or parent.pacman
        fixture.packages = fixture.packages or parent.packages
        fixture.services = parent.services + fixture.services
        fixture.system = {**parent.system, **fixture.system}

    for index, entry in enumerate(raw.get("entries", []) or []):
        if not isinstance(entry, Mapping):
            raise FixtureError(f"{name}: entry #{index} must be a mapping")
        fixture.entries.append(_parse_entry(entry, where=f"{name} entry #{index}"))
    return fixture


def merge_environment(
    fixture: Fixture,
    *,
    cwd: str | None = None,
    entries: list[Mapping[str, Any]] | None = None,
    pacman: Mapping[str, Any] | None = None,
    packages: Mapping[str, Any] | None = None,
) -> Fixture:
    """Overlay a lesson environment on top of a base fixture."""
    merged = Fixture(
        cwd=cwd or fixture.cwd,
        readonly_roots=fixture.readonly_roots,
        entries=list(fixture.entries),
        pacman=fixture.pacman,
        packages=fixture.packages,
        services=list(fixture.services),
        system=dict(fixture.system),
    )
    for index, entry in enumerate(entries or []):
        merged.entries.append(_parse_entry(entry, where=f"environment entry #{index}"))
    if pacman is not None:
        merged.pacman = dict(pacman)
    if packages is not None:
        merged.packages = dict(packages)
    return merged


def sim_state_from(fixture: Fixture) -> dict[str, Any] | None:
    """Seed ``SandboxSession.sim_state`` from a merged environment."""
    state: dict[str, Any] = {}
    if fixture.pacman:
        state["pacman"] = dict(fixture.pacman)
    if fixture.packages:
        state["packages"] = dict(fixture.packages)
    return state or None


def _ensure_parents(vfs: VFS, path: str) -> None:
    """Create missing ancestor directories as root-owned defaults."""
    missing: list[str] = []
    current = posixpath.dirname(path) or "/"
    while current != "/" and current not in vfs.nodes:
        missing.append(current)
        current = posixpath.dirname(current)
    for directory in reversed(missing):
        vfs.nodes[directory] = Node("dir", 0o755, 0, 0)


def build_vfs(fixture: Fixture) -> VFS:
    """Materialize a fixture as a :class:`VFS`.

    Nodes are inserted directly (no permission checks): a fixture describes the
    system as it would look *before* the learner starts, including nodes owned
    by root. Permissions matter afterwards, when commands mutate the tree.
    """
    vfs = VFS(readonly_roots=fixture.readonly_roots)
    ordered = sorted(fixture.entries, key=lambda item: (item.path.count("/"), item.path))
    for entry in ordered:
        if entry.path == "/":
            continue
        _ensure_parents(vfs, entry.path)
        kind = entry.kind
        node = Node(
            kind=kind,
            mode=entry.mode,
            uid=entry.uid,
            gid=entry.gid,
            content=entry.content if kind == "file" else "",
            target=entry.target if kind == "symlink" else None,
        )
        vfs.nodes[entry.path] = node
    _ensure_parents(vfs, fixture.cwd)
    if not vfs.exists(fixture.cwd):
        vfs.nodes[fixture.cwd] = Node("dir", 0o755, DEFAULT_UID, DEFAULT_GID)
    return vfs
