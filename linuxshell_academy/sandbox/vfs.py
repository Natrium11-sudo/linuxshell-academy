"""A small POSIX-like virtual filesystem.

The VFS is the only place where exercise state lives. Commands mutate it through
the methods below, which enforce two things realistically:

* read-only roots (``/usr``, ``/etc``, …) can never be written,
* the permission bits decide who may write, so a ``chmod 444`` file really
  rejects writes afterwards — without needing root.
"""

from __future__ import annotations

import posixpath
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import cast

from ..utils.paths import is_within, normalize_virtual_path

DEFAULT_UID = 1000
DEFAULT_GID = 1000
DEFAULT_READONLY_ROOTS = ("/usr", "/etc", "/var", "/boot", "/proc", "/sys", "/opt")


class VFSError(Exception):
    """Base class for filesystem errors."""


class VFSNotFound(VFSError):
    """Path does not exist."""


class VFSExists(VFSError):
    """Path already exists."""


class VFSNotADirectory(VFSError):
    """A path component is not a directory."""


class VFSIsADirectory(VFSError):
    """Operation expected a file but found a directory."""


class VFSPermissionDenied(VFSError):
    """Permission bits or read-only mount reject the operation."""


class VFSReadOnly(VFSPermissionDenied):
    """The path lives below a read-only root."""


class VFSLoop(VFSError):
    """Too many symlink levels."""


class VFSNotEmpty(VFSError):
    """Directory is not empty."""


@dataclass
class Node:
    """A file, directory or symlink."""

    kind: str
    mode: int = 0o644
    uid: int = DEFAULT_UID
    gid: int = DEFAULT_GID
    content: str = ""
    target: str | None = None
    mtime: float = field(default_factory=time.time)

    def clone(self) -> Node:
        return Node(
            kind=self.kind,
            mode=self.mode,
            uid=self.uid,
            gid=self.gid,
            content=self.content,
            target=self.target,
            mtime=self.mtime,
        )

    @property
    def size(self) -> int:
        return len(self.content.encode("utf-8"))

    def type_char(self) -> str:
        return {"dir": "d", "file": "-", "symlink": "l"}[self.kind]

    def mode_string(self) -> str:
        """``rwxr-xr-x`` style representation."""
        chars = []
        for shift in (6, 3, 0):
            bits = (self.mode >> shift) & 0o7
            chars.append("r" if bits & 0o4 else "-")
            chars.append("w" if bits & 0o2 else "-")
            chars.append("x" if bits & 0o1 else "-")
        return "".join(chars)


class VFS:
    """In-memory filesystem rooted at ``/``."""

    def __init__(
        self,
        uid: int = DEFAULT_UID,
        gid: int = DEFAULT_GID,
        readonly_roots: tuple[str, ...] | list[str] = DEFAULT_READONLY_ROOTS,
    ) -> None:
        self.uid = uid
        self.gid = gid
        self.readonly_roots = tuple(readonly_roots)
        self.nodes: dict[str, Node] = {"/": Node("dir", 0o755, 0, 0)}

    # ----------------------------------------------------------------- helpers
    def normalize(self, path: str, cwd: str = "/") -> str:
        return normalize_virtual_path(path, cwd)

    def _parent(self, path: str) -> str:
        return posixpath.dirname(path) or "/"

    def _is_readonly(self, path: str) -> bool:
        return any(is_within(path, root) for root in self.readonly_roots)

    def _bits_for(self, node: Node) -> int:
        if self.uid == node.uid:
            return (node.mode >> 6) & 0o7
        if self.gid == node.gid:
            return (node.mode >> 3) & 0o7
        return node.mode & 0o7

    def can_write(self, path: str) -> bool:
        node = self.get(path)
        return bool(self._bits_for(node) & 0o2)

    def _require_writable(self, path: str) -> None:
        if self._is_readonly(path):
            raise VFSReadOnly(path)
        parent = self._parent(path)
        parent_node = self.get(parent)
        if not self._bits_for(parent_node) & 0o2 or not self._bits_for(parent_node) & 0o1:
            raise VFSPermissionDenied(path)

    # ------------------------------------------------------------------ lookup
    def get(self, path: str) -> Node:
        """Node at ``path`` without following the final symlink."""
        if path not in self.nodes:
            raise VFSNotFound(path)
        return self.nodes[path]

    def exists(self, path: str) -> bool:
        return path in self.nodes

    def is_dir(self, path: str) -> bool:
        node = self.nodes.get(path)
        return bool(node and node.kind == "dir")

    def is_file(self, path: str) -> bool:
        node = self.nodes.get(path)
        return bool(node and node.kind == "file")

    def is_link(self, path: str) -> bool:
        node = self.nodes.get(path)
        return bool(node and node.kind == "symlink")

    def resolve(self, path: str, _depth: int = 0) -> str:
        """Follow symlinks in the final component and return the real path."""
        if _depth > 32:
            raise VFSLoop(path)
        node = self.get(path)
        if node.kind != "symlink" or not node.target:
            return path
        target = node.target
        if not target.startswith("/"):
            target = posixpath.join(self._parent(path), target)
        return self.resolve(normalize_virtual_path(target), _depth + 1)

    def kind(self, path: str) -> str:
        return self.get(self.resolve(path)).kind

    def listdir(self, path: str) -> list[str]:
        """Names inside ``path`` (without ``.`` and ``..``)."""
        real = self.resolve(path)
        node = self.get(real)
        if node.kind != "dir":
            raise VFSNotADirectory(path)
        prefix = real.rstrip("/") + "/"
        names = []
        for candidate in self.nodes:
            if candidate == real or not candidate.startswith(prefix):
                continue
            remainder = candidate[len(prefix):]
            if remainder and "/" not in remainder:
                names.append(remainder)
        return sorted(names)

    def walk(self, path: str) -> Iterator[tuple[str, Node]]:
        """Yield ``(path, node)`` for ``path`` and everything below it."""
        yield path, self.get(path)
        if self.is_dir(path):
            for name in self.listdir(path):
                child = posixpath.join(path, name)
                yield from self.walk(child)

    # -------------------------------------------------------------- mutations
    def mkdir(self, path: str, mode: int = 0o755, parents: bool = False) -> None:
        path = normalize_virtual_path(path)
        if self.exists(path):
            raise VFSExists(path)
        parent = self._parent(path)
        if not self.exists(parent):
            if not parents:
                raise VFSNotFound(parent)
            self.mkdir(parent, mode, parents=True)
        self._require_writable(path)
        if self.get(self.resolve(parent)).kind != "dir":
            raise VFSNotADirectory(parent)
        self.nodes[path] = Node("dir", mode, self.uid, self.gid)

    def write(self, path: str, content: str, append: bool = False) -> None:
        path = normalize_virtual_path(path)
        if self.exists(path):
            node = self.get(self.resolve(path))
            if node.kind == "dir":
                raise VFSIsADirectory(path)
            if self._is_readonly(self.resolve(path)):
                raise VFSReadOnly(path)
            if not self.can_write(self.resolve(path)):
                raise VFSPermissionDenied(path)
            node.content = node.content + content if append else content
            node.mtime = time.time()
            return
        parent = self._parent(path)
        if not self.exists(parent):
            raise VFSNotFound(parent)
        if self.get(self.resolve(parent)).kind != "dir":
            raise VFSNotADirectory(parent)
        self._require_writable(path)
        self.nodes[path] = Node("file", 0o644, self.uid, self.gid, content=content)

    def read(self, path: str) -> str:
        real = self.resolve(path)
        node = self.get(real)
        if node.kind == "dir":
            raise VFSIsADirectory(path)
        return node.content

    def remove(self, path: str, recursive: bool = False) -> None:
        path = normalize_virtual_path(path)
        if path == "/":
            raise VFSPermissionDenied(path)
        node = self.get(path)
        if node.kind == "dir":
            if not recursive:
                raise VFSIsADirectory(path)
            children = self.listdir(path)
            if children:
                if not recursive:
                    raise VFSNotEmpty(path)
                for child in children:
                    self.remove(posixpath.join(path, child), recursive=True)
        self._require_writable(path)
        self.nodes.pop(path, None)

    def rmdir(self, path: str) -> None:
        node = self.get(path)
        if node.kind != "dir":
            raise VFSNotADirectory(path)
        if self.listdir(path):
            raise VFSNotEmpty(path)
        self._require_writable(path)
        self.nodes.pop(path, None)

    def rename(self, src: str, dst: str) -> None:
        src = normalize_virtual_path(src)
        dst = normalize_virtual_path(dst)
        if src == dst:
            return
        node = self.get(src)
        if src == "/":
            raise VFSPermissionDenied(src)
        dst_node = self.nodes.get(dst)
        if dst_node is not None and dst_node.kind == "dir" and node.kind != "dir":
            raise VFSIsADirectory(dst)
        if self.exists(self._parent(dst)):
            if not self.is_dir(self._parent(dst)):
                raise VFSNotADirectory(self._parent(dst))
        else:
            raise VFSNotFound(self._parent(dst))
        self._require_writable(src)
        self._require_writable(dst)
        moving = {path: n for path, n in self.nodes.items() if is_within(path, src)}
        for path in moving:
            self.nodes.pop(path)
        for path, child in moving.items():
            new_path = dst + path[len(src):]
            self.nodes[new_path] = child

    def chmod(self, path: str, mode: int) -> None:
        real = self.resolve(path)
        if self._is_readonly(real):
            raise VFSReadOnly(path)
        node = self.get(real)
        if self.uid != node.uid:
            raise VFSPermissionDenied(path)
        node.mode = mode & 0o7777

    def chown(self, path: str, uid: int, gid: int) -> None:
        real = self.resolve(path)
        if self._is_readonly(real):
            raise VFSReadOnly(path)
        node = self.get(real)
        # Only root may change ownership. The exercise user never is root.
        if self.uid != 0 and (uid != node.uid or gid != node.gid):
            raise VFSPermissionDenied(path)
        node.uid = uid
        node.gid = gid

    def symlink(self, target: str, link_path: str) -> None:
        link_path = normalize_virtual_path(link_path)
        if self.exists(link_path):
            raise VFSExists(link_path)
        self._require_writable(link_path)
        self.nodes[link_path] = Node("symlink", 0o777, self.uid, self.gid, target=target)

    def touch(self, path: str) -> None:
        path = normalize_virtual_path(path)
        if self.exists(path):
            node = self.get(self.resolve(path))
            if node.kind == "dir":
                raise VFSIsADirectory(path)
            node.mtime = time.time()
            return
        self.write(path, "")

    # --------------------------------------------------------------- snapshots
    def snapshot(self) -> dict[str, object]:
        """Serialize state for persistence."""
        return {
            "uid": self.uid,
            "gid": self.gid,
            "readonly_roots": list(self.readonly_roots),
            "nodes": {
                path: {
                    "kind": node.kind,
                    "mode": node.mode,
                    "uid": node.uid,
                    "gid": node.gid,
                    "content": node.content,
                    "target": node.target,
                    "mtime": node.mtime,
                }
                for path, node in self.nodes.items()
            },
        }

    @classmethod
    def restore(cls, data: dict[str, object]) -> VFS:
        """Rebuild a VFS from :meth:`snapshot` output."""
        vfs = cls(
            uid=int(cast(int, data.get("uid", DEFAULT_UID))),
            gid=int(cast(int, data.get("gid", DEFAULT_GID))),
            readonly_roots=tuple(cast(tuple[str, ...], data.get("readonly_roots", DEFAULT_READONLY_ROOTS))),
        )
        vfs.nodes = {}
        nodes = data.get("nodes", {})
        if not isinstance(nodes, dict):
            raise VFSError("invalid snapshot")
        for path, raw in nodes.items():
            if not isinstance(raw, dict):
                raise VFSError("invalid snapshot node")
            vfs.nodes[str(path)] = Node(
                kind=str(raw["kind"]),
                mode=int(raw["mode"]),
                uid=int(raw.get("uid", DEFAULT_UID)),
                gid=int(raw.get("gid", DEFAULT_GID)),
                content=str(raw.get("content", "")),
                target=raw.get("target"),  # type: ignore[arg-type]
                mtime=float(raw.get("mtime", time.time())),
            )
        if "/" not in vfs.nodes:
            vfs.nodes["/"] = Node("dir", 0o755, 0, 0)
        return vfs
