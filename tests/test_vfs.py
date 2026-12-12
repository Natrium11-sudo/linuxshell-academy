"""Tests for the virtual filesystem: paths, permissions, links, snapshots."""

from __future__ import annotations

import pytest

from linuxshell_academy.sandbox.vfs import (
    VFS,
    Node,
    VFSExists,
    VFSIsADirectory,
    VFSNotEmpty,
    VFSNotFound,
    VFSPermissionDenied,
    VFSReadOnly,
)


@pytest.fixture()
def vfs() -> VFS:
    filesystem = VFS()
    # The test builds the tree as if it owned /; real sessions ship a fixture.
    filesystem.nodes["/"].mode = 0o777
    filesystem.mkdir("/home")
    filesystem.mkdir("/home/learner")
    return filesystem


def test_normalize_relative_and_dotdot(vfs: VFS) -> None:
    assert vfs.normalize("projects", "/home/learner") == "/home/learner/projects"
    assert vfs.normalize("../shared", "/home/learner/projects") == "/home/learner/shared"
    assert vfs.normalize("/etc/../etc/hosts", "/") == "/etc/hosts"


def test_write_read_and_append(vfs: VFS) -> None:
    vfs.write("/home/learner/notes.txt", "first\n")
    vfs.write("/home/learner/notes.txt", "second\n", append=True)
    assert vfs.read("/home/learner/notes.txt") == "first\nsecond\n"


def test_mkdir_requires_existing_parent(vfs: VFS) -> None:
    with pytest.raises(VFSNotFound):
        vfs.mkdir("/home/learner/a/b")
    vfs.mkdir("/home/learner/a/b", parents=True)
    assert vfs.is_dir("/home/learner/a/b")


def test_mkdir_twice_raises(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/logs")
    with pytest.raises(VFSExists):
        vfs.mkdir("/home/learner/logs")


def test_read_directory_raises(vfs: VFS) -> None:
    with pytest.raises(VFSIsADirectory):
        vfs.read("/home/learner")


def test_remove_recursive_required(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/old")
    vfs.write("/home/learner/old/file.txt", "x")
    with pytest.raises(VFSIsADirectory):
        vfs.remove("/home/learner/old")
    vfs.remove("/home/learner/old", recursive=True)
    assert not vfs.exists("/home/learner/old")


def test_rmdir_refuses_non_empty(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/old")
    vfs.write("/home/learner/old/file.txt", "x")
    with pytest.raises(VFSNotEmpty):
        vfs.rmdir("/home/learner/old")


def test_readonly_root_rejects_writes(vfs: VFS) -> None:
    # /etc exists in every real fixture, owned by root.
    vfs.nodes["/etc"] = Node("dir", 0o755, 0, 0)
    with pytest.raises(VFSReadOnly):
        vfs.write("/etc/passwd", "root:x:0:0\n")
    vfs.nodes["/etc/hosts"] = Node("file", 0o644, 0, 0, content="127.0.0.1 localhost\n")
    with pytest.raises(VFSReadOnly):
        vfs.write("/etc/hosts", "changed\n")
    with pytest.raises(VFSReadOnly):
        vfs.mkdir("/etc/conf.d")


def test_permission_bits_block_writes(vfs: VFS) -> None:
    vfs.write("/home/learner/notes.txt", "private\n")
    vfs.chmod("/home/learner/notes.txt", 0o444)
    with pytest.raises(VFSPermissionDenied):
        vfs.write("/home/learner/notes.txt", "changed\n")
    vfs.chmod("/home/learner/notes.txt", 0o644)
    vfs.write("/home/learner/notes.txt", "changed\n")
    assert vfs.read("/home/learner/notes.txt") == "changed\n"


def test_chown_requires_root(vfs: VFS) -> None:
    vfs.write("/home/learner/notes.txt", "x")
    with pytest.raises(VFSPermissionDenied):
        vfs.chown("/home/learner/notes.txt", 0, 0)


def test_symlink_resolution_and_dangling(vfs: VFS) -> None:
    vfs.write("/home/learner/target.txt", "content\n")
    vfs.symlink("/home/learner/target.txt", "/home/learner/link.txt")
    assert vfs.kind("/home/learner/link.txt") == "file"
    assert vfs.read("/home/learner/link.txt") == "content\n"
    assert vfs.is_link("/home/learner/link.txt")

    vfs.symlink("/home/learner/missing.txt", "/home/learner/dangling")
    with pytest.raises(VFSNotFound):
        vfs.resolve("/home/learner/dangling")


def test_relative_symlink_is_resolved_from_link_directory(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/projects")
    vfs.write("/home/learner/projects/app.py", "print('hi')\n")
    vfs.symlink("projects/app.py", "/home/learner/app.py")
    assert vfs.read("/home/learner/app.py") == "print('hi')\n"


def test_rename_moves_subtree(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/src")
    vfs.write("/home/learner/src/main.py", "x")
    vfs.rename("/home/learner/src", "/home/learner/app")
    assert vfs.is_file("/home/learner/app/main.py")
    assert not vfs.exists("/home/learner/src")


def test_listdir_and_walk(vfs: VFS) -> None:
    vfs.mkdir("/home/learner/projects")
    vfs.write("/home/learner/projects/a.txt", "a")
    vfs.write("/home/learner/notes.txt", "n")
    assert vfs.listdir("/home/learner") == ["notes.txt", "projects"]
    walked = {path for path, _ in vfs.walk("/home/learner")}
    assert "/home/learner/projects/a.txt" in walked


def test_snapshot_roundtrip(vfs: VFS) -> None:
    vfs.write("/home/learner/notes.txt", "hello\n")
    vfs.chmod("/home/learner/notes.txt", 0o600)
    restored = VFS.restore(vfs.snapshot())
    assert restored.read("/home/learner/notes.txt") == "hello\n"
    assert restored.get("/home/learner/notes.txt").mode == 0o600
