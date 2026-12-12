"""Rootless exercise sandbox: virtual filesystem, shell parser, command library.

Nothing in this package executes user input. Commands are implemented in Python
against an in-memory VFS; the only external process is ``man`` (see
``commands/tooling.py``), invoked with a fixed argument list and a timeout.
"""

from __future__ import annotations

from .session import ExecutionResult, SandboxSession
from .vfs import VFS, VFSNotFound, VFSPermissionDenied, VFSReadOnly

__all__ = [
    "ExecutionResult",
    "SandboxSession",
    "VFS",
    "VFSNotFound",
    "VFSPermissionDenied",
    "VFSReadOnly",
]
