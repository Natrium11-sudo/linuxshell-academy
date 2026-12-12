"""Command policy: which commands exist, and what to say about the rest.

The practice shell has no allowlist escape hatch: a command either has a Python
implementation in ``commands/`` or it is refused with an explanation. There is no
code path from user input to a process.
"""

from __future__ import annotations

#: Commands that exist as simulations but are intentionally not executed.
SIMULATED_ONLY: frozenset[str] = frozenset(
    {"vim", "nano", "vi", "top", "htop", "ssh", "scp", "rsync", "git", "curl", "wget", "ping", "ip", "ss"}
)

#: Commands that need root; refused with a teaching message.
PRIVILEGED: frozenset[str] = frozenset({"su", "doas"})

#: Interactive tools whose absence gets a specific explanation.
EXPLAINED = {
    "vim": "sandbox.unavailable.vim",
    "vi": "sandbox.unavailable.vim",
    "nano": "sandbox.unavailable.nano",
    "top": "sandbox.unavailable.top",
    "htop": "sandbox.unavailable.htop",
    "ssh": "sandbox.unavailable.ssh",
    "scp": "sandbox.unavailable.ssh",
    "rsync": "sandbox.unavailable.ssh",
    "git": "sandbox.unavailable.git",
    "ping": "sandbox.unavailable.ping",
    "curl": "sandbox.unavailable.curl",
    "wget": "sandbox.unavailable.wget",
    "ip": "sandbox.unavailable.generic",
    "ss": "sandbox.unavailable.generic",
    "mount": "sandbox.unavailable.generic",
    "fdisk": "sandbox.unavailable.generic",
    "blkid": "sandbox.unavailable.generic",
    "lsblk": "sandbox.unavailable.generic",
}

#: Directories treated as executable search paths by ``which``/``whereis``.
BIN_DIRS: tuple[str, ...] = ("/usr/local/bin", "/usr/bin", "/bin")
