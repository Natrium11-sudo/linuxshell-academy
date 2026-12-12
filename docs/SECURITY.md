# Security model

The app is designed so that a learner cannot damage the machine it runs on,
even by typing the most destructive commands they can think of.

## Guarantees

1. **No user command reaches a real shell.** There is no `subprocess`, no
   `os.system`, no `pty` for learner input. Commands are interpreted by a Python
   implementation over an in-memory VFS.
2. **No network.** No module imports `socket`, `urllib`, `http`, `requests`,
   `httpx` or similar. `tests/test_no_network.py` parses the package with `ast`
   and fails on such an import; content is scanned for tracking endpoints.
3. **No root.** The simulated user is uid/gid 1000. `sudo` is explained and
   refused; `chown` and writes below `/usr`, `/etc`, `/var`, `/boot`, `/proc`,
   `/sys`, `/opt` are rejected by the VFS.
4. **No real package operations.** `pacman`, `yay`, `paru` and `makepkg` mutate
   only a simulated database in memory. Nothing is downloaded, installed or
   built. `pacman`'s destructive flags (`-Rdd`, `-Sy <pkg>`) are explained.
5. **No filesystem writes outside the app's own data directory.** The only
   files written are `state.db` and snapshots below
   `$XDG_DATA_HOME/linuxshell-academy/`, plus logs below
   `$XDG_STATE_HOME/linuxshell-academy/`.

## The safety scanner

`data/safety/dangerous_patterns.yaml` is loaded into `SafetyScanner`. Each
pattern has an id, a regex, a severity (`critical`, `warning`, `info`), and
bilingual `title`, `why` and `safer` texts.

* `critical` — the line is rejected before tokenizing. The session returns exit
  code 1 with an explanation, changes nothing, and does not add a history
  record (so a check can never be satisfied by a blocked line).
* `warning` — the line runs, but the warning is attached to the result and
  shown in the UI (`chmod 777`, `rm -rf ~`, `pacman -Rdd`).
* `info` — educational note only.

A built-in fallback list exists in `sandbox/safety.py` in case the YAML file is
missing, so a packaging mistake cannot silently disable protection.

### Covered patterns (excerpt)

| Id | Example | Severity |
| --- | --- | --- |
| `rm_root` | `rm -rf /` | critical |
| `mkfs` | `mkfs.ext4 /dev/sda1` | critical |
| `dd_device` | `dd if=… of=/dev/sda` | critical |
| `redirect_device` | `cat x > /dev/sda` | critical |
| `chmod_root` | `chmod -R 777 /` | critical |
| `fork_bomb` | `:(){ :\|:& };:` | critical |
| `curl_pipe_sh` | `curl … \| sh` | critical |
| `rm_rf_home` | `rm -rf ~` | warning |
| `chmod_777` | `chmod 777 file` | warning |
| `pacman_rdd` | `pacman -Rdd pkg` | warning |

Adding a pattern is a content change only: extend the YAML, add a test line to
`tests/test_safety.py`.

## Why the sandbox is realistic anyway

Safety does not come from crippling the shell. The VFS enforces permissions
with owner/group/other bits, so `chmod 444 file` really makes the file
read-only afterwards, and `chmod 600` really hides it from group and others.
Read-only roots behave like a mounted system. The learner sees the same error
classes (`Permission denied`, `No such file or directory`, `Is a directory`)
they would see on Arch — produced by `VFSPermissionDenied`, `VFSNotFound`,
`VFSIsADirectory` and localized in the UI.

## Threat model and non-goals

* **In scope:** a curious learner typing destructive commands; a malicious
  lesson file or translation bundle; an accidental packaging mistake that
  removes the safety data.
* **Out of scope:** an attacker with code execution in the Python process
  (they could import `subprocess` themselves), a compromised PyPI dependency,
  and terminal escape sequences in content. Content is trusted, reviewed in
  the repository, and never fetched at runtime.

## Reporting

Security issues in the sandbox or the safety data should be reported privately
to the maintainers before public disclosure. Include the exact line that
bypassed the scanner and the expected outcome.
