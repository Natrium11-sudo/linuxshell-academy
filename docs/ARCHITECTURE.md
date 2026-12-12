# Architecture

LinuxShell Academy is a Textual application with a strict separation between UI,
exercise logic, content and persistence. Nothing in the UI decides whether a
task is solved; nothing in the sandbox knows about Textual.

## Layers

```
ui/            Textual screens, theme, formatting          (presentation)
checker/       state-based checks + engine                 (evaluation)
sandbox/       VFS, lexer, parser, session, commands       (simulation)
content/       YAML models, parser, validator, repository  (content)
i18n/          LocalizedText/List, bundle loader, translator
storage/       SQLite schema, settings, progress, snapshots
config.py      XDG paths, defaults, supported values
app.py         composition root: owns stores, repository, translator
```

Dependency direction is downwards only. `ui` imports everything below it;
`sandbox` imports `content` models only for reference data handed in by the
caller, never `ui` or `storage`.

## Runtime objects

| Object | Lifetime | Responsibility |
| --- | --- | --- |
| `LinuxShellApp` | process | Owns `Database`, `SettingsStore`, `ProgressStore`, `ContentRepository`, `Translator`; computes the icon set; routes global keys |
| `ContentRepository` | process | Loads and caches lessons and command entries; collects parse errors |
| `Translator` | process | Looks up `key` with `locale → en → ⟨key⟩` fallback, logs misses |
| `SandboxSession` | per practice screen | The simulated shell: cwd, env, aliases, history, VFS, sim state |
| `ProgressStore` | process | Lesson/task/quiz progress in SQLite |
| `SandboxStore` | process | Saves/restores a session snapshot per lesson |

## One command, end to end

1. `PracticeScreen` passes the input line to `SandboxSession.run`.
2. `SafetyScanner.scan` matches the line against `data/safety/dangerous_patterns.yaml`.
   A `critical` hit returns immediately with a bilingual explanation; nothing
   is parsed and nothing changes.
3. `lexer.tokenize` splits the line into words/operators, keeping quoting
   information. `shellparser.parse` builds jobs → pipelines → simple commands,
   expanding `$VAR`, `~` and `*` through the session.
4. Each simple command is dispatched through `sandbox/commands/registry.py` to a
   handler (`filesystem`, `text`, `permissions`, `system`, `tooling`,
   `pacman_sim`). Pipes pass the previous stdout as stdin; redirects write to
   the VFS; `&&`/`||` short-circuit.
5. A `CommandRecord` (argv, exit code, stdout, stderr, cwd before/after) is
   appended to the session history.
6. `PracticeScreen` runs the task's checks through `checker.engine.check_task`.
   Each check reads state (VFS node, mode, history, sim database) and returns
   `(ok, reason_key, params)`; failures render a localized hint.
7. On success, `ProgressStore.record_attempt` marks the task solved and the
   session snapshot is saved so the next visit continues in place.

## Why a custom shell instead of subprocess

* It works without root, in containers, and in CI.
* It is deterministic and fast: no processes, no timing, no filesystem races.
* It can inspect state exactly (octal modes, inode-like nodes, simulated
  package DB), which is what the checks need.
* It cannot damage the host, even if the parser has a bug.

The only subprocess in the codebase is an optional, read-only call to the
system `man` binary (`sandbox/commands/tooling.py`), and only when the user
enables *Use real man pages*.

## Content pipeline

`ContentRepository` parses every `data/lessons/**/*.yaml` and
`data/commands/*.yaml` at startup. Parse failures are collected, not raised,
so a broken lesson does not take down the app; `--validate` reports them with
file and field. `content/validator.py` additionally checks cross references:
lesson prerequisites exist, `related_commands` resolve, task solutions are
non-empty, every check type is implemented, and every command used in a
solution is known to the sandbox. `--validate` also runs every lesson solution
in a fresh practice environment and reports checks that do not pass; the test
suite enforces the same contract in both locales.

## Extension points

* **New command**: implement a handler in `sandbox/commands/`, register it with
  `@command("name")`, add a reference YAML, add tests.
* **New check type**: add a function to `checker/checks.py` and register it in
  `CHECK_TYPES`; add it to `PATH_CHECKS` if it takes a `path`.
* **New lesson**: add a YAML file and validate. No Python change.
* **New language**: add `data/translations/<locale>/*.yaml` and a
  `LocaleLabel`; `LOCALES` in `config.py` is the only code change.

## Persistence

SQLite (`storage/db.py`) with `PRAGMA user_version` migrations. Tables:
`settings`, `lesson_progress`, `task_progress`, `quiz_progress`. Session
snapshots are JSON files under `sandboxes/`. Writes are wrapped in
transactions; the database is opened with a busy timeout so two terminal
windows do not corrupt it. `--export`/`--import` write and merge a JSON file
that contains lesson, task and quiz progress only (`storage/backup.py`);
settings and snapshots stay on the machine that created them.
