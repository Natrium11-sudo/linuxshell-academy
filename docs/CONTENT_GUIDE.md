# Content guide

All learning content is data. Adding a lesson or a command never requires a
Python change. Run `linuxshell-academy --validate` after every edit; the test
suite also runs each lesson's solutions against its checks in English and
German.

## Lesson files

One lesson per YAML file under `data/lessons/<module>/<order>_<slug>.yaml`.
The id must be unique and stable — progress is keyed by it.

```yaml
schema_version: 1
id: filesystem_01
module: 02_filesystem
order: 1
level: beginner                # beginner | intermediate | advanced
estimated_minutes: 8
prerequisites: [basics_01]     # lesson ids, validated
tags: [cd, pwd, paths]
systems: [arch]                # optional: arch | fedora | ubuntu (default: all)

title:   { en: "Navigating the filesystem", de: "Im Dateisystem navigieren" }
summary: { en: "…", de: "…" }
goals:
  en: ["…"]
  de: ["…"]

theory:
  - heading: { en: "…", de: "…" }
    body:    { en: "…", de: "…" }   # Markdown, may use `code`

examples:
  - command: "cd projects"
    explanation: { en: "…", de: "…" }
    output: "…"                     # optional, shown as a block

environment:
  base: learner_home                # data/fixtures/<name>.yaml
  cwd: /home/learner
  entries:                          # optional, merged over the fixture
    - { path: /home/learner/notes.txt, kind: file, content: "hello\n", mode: "0644" }
  pacman:                           # optional, simulated pacman database
    repositories: [...]
  packages:                         # optional, simulated dnf/apt database
    manager: dnf                    # dnf (Fedora) or apt (Ubuntu)
    repos: [fedora, updates]
    packages: [...]
    installed: [bash, dnf]

tasks:
  - id: task_1
    text: { en: "…", de: "…" }
    hint: { en: "…", de: "…" }
    solution:
      commands: ["cd projects"]
      explanation: { en: "…", de: "…" }
    checks:
      - type: current_directory_is
        params: { path: /home/learner/projects, fail_hint: { en: "…", de: "…" } }

quiz:
  - id: q1
    question: { en: "…", de: "…" }
    options:
      - { text: { en: "…", de: "…" }, correct: true }
      - { text: { en: "…", de: "…" } }
    explanation: { en: "…", de: "…" }

related_commands: [cd, pwd, ls]
simulation_note: { en: "…", de: "…" }
archwiki:
  - title: { en: "…", de: "…" }
    url: "https://wiki.archlinux.org/title/…"
```

### Distributions

Lessons without `systems` are shown for every distribution. Use `systems` only
where the content really differs — today that is the package management module,
where `pacman_01` is for Arch, `dnf_01` for Fedora and `apt_01` for Ubuntu. The
distribution is chosen in the settings (*Einstellungen → Lernen → Distribution*)
and filters the learning path, the *Continue* entry and the progress counters.
Each distribution should keep at least one lesson per module it covers.

### Rules

* **English is mandatory, German is expected.** Every localized field needs
  `en`; `de` is checked by `--validate`. Content is read with an
  `en` fallback, so a missing German string degrades to English, never to a
  blank.
* **Commands, flags and paths are never translated.** They are code.
* **A task needs at least one check**, and the solution must pass it. The test
  `tests/test_content.py` runs every solution in a fresh environment, per
  locale.
* **Never check the typed text.** Use `command_executed` only when the exact
  invocation matters (e.g. teaching `ls -l`); otherwise check the result
  (`path_exists`, `permissions_are`, `file_contents`, `current_directory_is`).
  This is what lets alternative solutions pass.
* **Give a `fail_hint`** for every check. It is shown when the check fails and
  is the main teaching moment.
* **Keep tasks small.** 2–3 tasks per lesson, each solvable in one or two
  commands, is the sweet spot.
* **Fixtures are shared.** If a lesson needs a special starting state, add
  `entries` to the lesson instead of editing `data/fixtures/`; other lessons
  use the same base.

## Check types

| Type | Params | Passes when |
| --- | --- | --- |
| `command_executed` | `argv`, `match` (`exact`/`contains`), `ignore_exit_code` | a successful history entry matches |
| `commands_in_order` | `sequence` (list of argv lists) | the sequence appears in order |
| `current_directory_is` | `path` | cwd resolves to `path` |
| `path_exists` | `path`, `kind` (`file`/`dir`/`symlink`) | the node exists with that kind |
| `path_absent` | `path` | the path does not exist |
| `permissions_are` | `path`, `mode` (octal string), `owner`, `group` | mode and ownership match |
| `file_contents` | `path`, `equals`/`contains`/`regex` | content matches |
| `listing_equals` | `path`, `entries`, `hidden` (`include`/`ignore`) | directory listing is exactly the set |
| `output_matches` | `pattern`, `scope` (`last`/`all`), `stream` | a regex matches the output |
| `exit_code_is` | `value` | the last command exited with `value` |
| `sim_state` | `area` (`pacman`/`dnf`/`apt`), `field` (`installed`/`version`/`reason`), `package`, `value` | simulated package state matches |

`current_directory_is` and every path check normalize relative paths against
the session cwd, so `path: projects` and `/home/learner/projects` are
equivalent while the learner is in `/home/learner`.

## Command reference entries

One file per command in `data/commands/<name>.yaml`. Fields: `name`, `short`,
`description`, `syntax`, `options` (list of `flag` + `description`),
`examples`, `mistakes` (per locale), `risk`, `when`, `related`, `man`,
`archwiki`. `man <name>` inside the practice shell renders this data as a
manual page, so the fields should read like one.

`related` must only name commands that have an entry; `--validate` warns
otherwise. If the command exists in the sandbox but has no reference entry yet,
that is fine — the reference is a subset.

## Translations

`data/translations/<locale>/{app,screens,feedback,sandbox}.yaml`. Keys are
dotted (`practice.task_solved`), values may contain `{name}` placeholders.
`--validate` reports keys present in English but missing in another locale;
`tests/test_i18n.py` asserts both locales load completely and that no key is
missing at runtime.

## Style

* Address the learner as "you" / "du", not "the user".
* Explain *why* a command exists, not only what it does.
* Show the failure mode (the `mistakes` list) — beginners learn most from the
  error they are about to make.
* Use backticks for anything the learner types.
* Never claim a command is simulated when it is real, or the other way round.
  The `simulation_note` field exists for exactly this.
