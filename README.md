# LinuxShell Academy

[![Downloads](https://img.shields.io/github/downloads/Natrium11-sudo/linuxshell-academy/total?label=Downloads)](https://github.com/Natrium11-sudo/linuxshell-academy/releases)

Learn the Linux command line by doing — on Arch Linux, Fedora or Ubuntu — in a terminal UI, completely offline, inside a simulated shell that cannot touch your real system.

![LinuxShell Academy home screen](docs/screenshots/home.png)

## Why it exists

LinuxShell Academy is for people who want to become comfortable on the Linux command line without risking their own machine. It teaches real commands through short lessons and practice tasks, but every command runs inside a safe, in-memory virtual filesystem. You can experiment, make mistakes and try again.

## Highlights

- **Learn by doing.** 19 lessons across 9 modules, from the first prompt to safe system administration.
- **Safe by construction.** Commands run in a Python shell interpreter over an in-memory virtual filesystem. Destructive lines like `rm -rf /`, `mkfs`, `dd of=/dev/...`, fork bombs and `curl ... | sh` are blocked before parsing and explained clearly.
- **Checks the real outcome.** Practice tasks are graded against filesystem state, command history or the simulated package database — so alternative correct solutions count.
- **Built for your distro.** Pick Arch Linux, Fedora or Ubuntu in settings. The learning path shows the matching package-management lessons (`pacman`, `dnf` or `apt`).
- **Offline by default.** No login, no telemetry. The bundled lessons, command reference and manual pages work without a network connection.
- **Bilingual interface.** English and German are built in. Commands, flags and paths stay English, as they are on a real system.
- **Real terminal UI.** A keyboard-driven Textual interface with a command reference, progress tracking, quizzes and themes.

## Screenshots

| Learning path | Lesson |
| --- | --- |
| ![Learning path](docs/screenshots/lessons.png) | ![Lesson view](docs/screenshots/lesson.png) |

| Practice shell | Command reference |
| --- | --- |
| ![Practice shell](docs/screenshots/practice.png) | ![Command reference](docs/screenshots/reference.png) |

## What you learn

1. **Basics** — the shell, the prompt, getting help
2. **Filesystem & paths** — navigation, absolute and relative paths
3. **Files** — create, copy, move, delete, find and inspect
4. **Permissions** — modes, ownership, sudo
5. **Text & pipes** — redirection, pipes, searching with grep
6. **Processes** — jobs, signals, services, logs, disk usage
7. **Packages** — `pacman` (Arch), `dnf` (Fedora) or `apt` (Ubuntu)
8. **Shell** — aliases, variables, history, exit codes
9. **Safe administration** — careful habits for real systems

The app also includes a **48-command reference** with syntax, options, examples, common mistakes and related commands.

## Requirements

- Linux (any distribution with Python works; developed and tested on Arch Linux)
- Python **3.11+**
- A terminal of at least **80×24** (100×30 recommended)
- Runtime dependencies: [`textual`](https://textual.textualize.io/) and `PyYAML`

## Install

### From source

```bash
git clone https://github.com/Natrium11-sudo/linuxshell-academy.git
cd linuxshell-academy
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/linuxshell-academy
```

You can also run it without installing the package:

```bash
.venv/bin/python -m linuxshell_academy
```

### Arch Linux package

A `PKGBUILD` is included. Build and install it from the project checkout:

```bash
makepkg -si
linuxshell-academy
```

The package installs the application and the bundled content. Nothing is downloaded at runtime.

## Usage

Start the app:

```bash
linuxshell-academy
```

Useful command-line options:

```bash
linuxshell-academy --lang de       # start in German and store it as default
linuxshell-academy --lang en       # start in English and store it as default
linuxshell-academy --list-lessons  # list lesson ids and titles
linuxshell-academy --validate      # validate all bundled content
linuxshell-academy --export progress.json
linuxshell-academy --import progress.json
```

### Keyboard controls

| Key | Action |
| --- | --- |
| `↑` `↓` | Move through lists, menus and settings fields |
| `←` `→` | Change a value in settings |
| `Enter` | Open / confirm / run the command |
| `Esc` | Go back (clears a search field first) |
| `1`–`6` | Quick menu entries and quiz answers |
| `C` | Continue with the next unfinished lesson |
| `P` / `Q` | Practice / quiz for the current lesson |
| `F1` | Help (in practice: hint for the current task) |
| `F2` | Learning path |
| `F3` | Command reference |
| `F4` | Settings |
| `F5` | Check the current task |
| `F6` | Progress (in practice: next task) |
| `F7` | Reset the current task environment |
| `F8` | Reset the lesson environment |
| `F9` | Show the solution (after trying) |
| `/` | Search lessons |
| `Tab` / `Shift+Tab` | Move between controls |
| `PgUp` `PgDn` | Scroll long content |
| `Ctrl+P` | Command palette |
| `Ctrl+T` | Cycle color themes |
| `Ctrl+B` | Cycle background mode |
| `Ctrl+Q` | Quit |

## How the safe shell works

LinuxShell Academy does **not** execute your input on your real system. Commands are parsed and run by a Python interpreter against a virtual filesystem seeded for each lesson.

- Normal command-line learning happens locally in the simulated environment.
- Dangerous commands are detected and blocked before execution, with an explanation.
- Package management is simulated (`pacman`, `dnf`, `apt`) so you can practice safely.
- `man`, `whatis` and `apropos` use bundled offline content. If enabled, the app can fall back to local system man pages (read-only, no network).

## Optional AI assistant

The AI assistant is **off by default**. You can enable it in *Settings → AI assistant* and configure an OpenAI-compatible endpoint (OpenAI, OpenRouter, Groq, Ollama, LM Studio, etc.).

When enabled, the practice shell supports:

- `man --ask <question>` — ask for help in the interface language
- `man --learn <topic>` — generate a new lesson draft
- `man --ai` — show the current assistant configuration

Generated lessons are validated and test-run in the simulated shell before they are saved to `~/.local/share/linuxshell-academy/lessons/`.

## Data locations

LinuxShell Academy follows the XDG base directory specification:

| Path | Contents |
| --- | --- |
| `~/.local/share/linuxshell-academy/state.db` | Settings, progress, quiz results |
| `~/.local/share/linuxshell-academy/sandboxes/` | Saved practice environments |
| `~/.local/share/linuxshell-academy/lessons/` | Generated lessons (optional AI feature) |
| `~/.local/state/linuxshell-academy/` | Logs |

Useful overrides:

- `LINUXSHELL_DATA` or `--data-dir` — use a different content directory
- `--db` — use a different database file

## Project structure

```text
linuxshell_academy/   application code (UI, shell, checker, content, storage)
data/                 bundled lessons, commands, translations and safety rules
docs/                 project notes and screenshots
homepages/            project homepage (German/English)
tests/                automated tests
```

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/mypy
```

Validate bundled content:

```bash
.venv/bin/python -m linuxshell_academy --validate
```

## License

MIT — see [LICENSE](LICENSE).
