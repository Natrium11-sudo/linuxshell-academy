# LinuxShell Academy — Technischer Plan (v0.1 Draft)

> Status: **Umgesetzt — historisches Planungsdokument.** Die App ist
> implementiert; der aktuelle Stand steht in `README.md` und
> `docs/ARCHITECTURE.md`. Dieses Dokument bleibt als Begründung der
> Architektur- und Umfangsentscheidungen erhalten.
> Ursprüngliches Ziel: Produkt, Architektur, Datenmodell, Sicherheitskonzept,
> MVP, Roadmap, Risiken und die ersten Inhalte so festlegen, dass die
> Implementierung ohne Nachverhandlungen beginnen kann.

---

## 1. Produktbeschreibung

**LinuxShell Academy** ist eine vollständig offline laufende Lern-App für das
Linux-Terminal mit klarem Fokus auf Arch Linux. Sie verbindet kurze,
verständliche Erklärungen mit sofortiger praktischer Übung in einer
eingebetteten, sicheren Übungsumgebung und prüft den *tatsächlichen Zustand*
dieser Umgebung statt nur den getippten Befehl.

**Kernprinzip:** *Learn by doing, not just by reading.*

| Aspekt | Entscheidung |
| --- | --- |
| Form | TUI (Terminal-UI) mit Textual, ein Prozess, keine Server |
| Sprachen | Englisch (Default + Fallback) und Deutsch, vollständig |
| Datenhaltung | lokal: SQLite (Fortschritt, Einstellungen), YAML (Inhalte) |
| Netzwerk | keins. Keine Telemetrie, keine Accounts, keine API-Calls |
| Ausführung | kein Nutzerbefehl erreicht jemals eine echte Shell (siehe §6) |

**Nutzenversprechen**

- Einsteiger lernen `pwd`/`cd`/`ls` bis `pacman` in einem geführten Pfad.
- Jede Aufgabe wird gegen den Zustand der Übungsumgebung geprüft, nicht gegen
  eine Zeichenkette — mehrere richtige Lösungen bleiben möglich.
- Fehler werden erklärt: *warum* ist ein Befehl falsch, *was* wäre richtig,
  *warum* ist ein Befehl gefährlich.
- Sprache ist jederzeit umschaltbar und bleibt erhalten.

**Nicht-Ziele (bewusst)**

- Kein Ersatz für ein echtes Terminal, keine echte Systemadministration.
- Keine Cloud, keine Synchronisation, keine Gamification-Ökonomie.
- Keine Installation, keine Systemänderung, keine Root-Aktionen.
- Kein vollständiger Bash-Interpreter — ein bewusst begrenzter, dokumentierter
  Übungsinterpreter (siehe §6.7 zu den Grenzen).

**Zielgruppe**

1. Arch-Einsteiger nach der Installation („Ich habe ein Terminal, was jetzt?“)
2. GUI-Umsteiger, die Dateimanager-Aufgaben im Terminal erledigen wollen
3. Lernende, die Pacman/systemd/Arch-Workflows strukturiert verstehen wollen
4. Fortgeschrittene, die Lücken schließen und Befehle nachschlagen wollen

---

## 2. Architekturübersicht

### 2.1 Stack-Entscheidung und Begründung

| Baustein | Wahl | Begründung | Verworfene Alternativen |
| --- | --- | --- | --- |
| Sprache | Python ≥ 3.11 | schnell entwickelt, gute Testbarkeit, in Arch als `python` vorhanden | Go/Rust (mehr Aufwand, kein Mehrwert für TUI + Inhalte) |
| TUI | **Textual** (auf Rich) | Widgets, Layout mit Breakpoints, CSS-ähnliche Styles, `Pilot`-Testbarkeit, `python-textual` ist in Arch `extra` | `prompt_toolkit` (zu niedrig), `urwid` (älter, sperriger), `curses` (Handarbeit) |
| Shell | eigener **Sandbox-Interpreter** + begrenzte Befehlsbibliothek | deterministisch, prüfbar, 100 % sicher, ohne Root lauffähig, offline | echtes `bash` im Container (siehe §6.6) |
| Inhalte | YAML | gut lesbar/diffbar, mehrsprachig inline, keine DB nötig | JSON (keine Kommentare), TOML (schlecht für lange Texte) |
| Fortschritt | SQLite (`sqlite3` aus der Stdlib) | transaktional, migrationsfähig, keine Extra-Abhängigkeit | JSON-Dateien (Race Conditions, kein Schema) |
| Tests | `pytest`, `pytest-asyncio`, `pytest-cov` | Standard; `pytest-asyncio` für Textual-`run_test` | unittest (weniger Komfort) |
| Paketierung | `pyproject.toml` (hatchling), später `PKGBUILD` | Standard, pipx/uv-fähig | setuptools (mehr Boilerplate) |

**Laufzeitabhängigkeiten: genau zwei** — `textual`, `PyYAML`. Alles andere ist
Standardbibliothek. Das hält den PKGBUILD trivial und die Offline-Garantie
prüfbar.

**Warum TUI zuerst (statt GTK4/libadwaita):** Der Lerngegenstand *ist* das
Terminal. Eine TUI trainiert die Zielumgebung, startet in jeder SSH-Session,
braucht keinen Display-Server und bleibt im Vergleich zu GTK wartungsarm und
mit wenigen Abhängigkeiten paketierbar. GTK4 wäre die richtige Wahl für eine
spätere „LinuxShell Academy Desktop“-Variante; die Schichten (Inhalte, i18n,
Sandbox, Checker, Storage) sind davon unabhängig und wiederverwendbar.

### 2.2 Schichten

```text
┌────────────────────────────────────────────────────────────────────┐
│ ui/            Textual-Screens & Widgets (nur Darstellung)          │
│                Home · Lernpfad · Lektion · Practice · Lexikon ·      │
│                Quiz · Settings · Progress · Safety                   │
└───────────────▲───────────────────────────────▲────────────────────┘
                │ liest Modelle                  │ ruft Aktionen
┌───────────────┴───────────────┐  ┌────────────┴────────────────────┐
│ content/  YAML → Modelle      │  │ sandbox/ + checker/              │
│ parser · validator · repo     │  │ Session · VFS · Policy · Safety  │
└───────────────▲───────────────┘  │ Checker-Engine + Check-Typen     │
                │                  └────────────┬────────────────────┘
┌───────────────┴───────────────┐  ┌────────────┴────────────────────┐
│ data/  lessons · commands ·   │  │ storage/  SQLite                  │
│ translations · fixtures ·     │  │ progress · settings · snapshots   │
│ safety-patterns               │  └───────────────────────────────────┘
└───────────────────────────────┘
        i18n/ liegt quer: von ui, content und checker genutzt
```

**Regeln, die den Code sauber halten**

- `ui/` enthält **keine** Prüf- oder Sandbox-Logik und **keine** Textliterale.
- `checker/` kennt nur Modelle + Sandbox-Zustand, niemals Textual.
- `sandbox/` führt **nichts** extern aus (einzige Ausnahme: `man`, §6.8).
- Alle sichtbaren Strings kommen aus `i18n/`, alle Inhalte aus `data/`.
- Kein Modul außer `storage/` spricht mit SQLite.

### 2.3 Laufzeitpfade (XDG-konform)

| Zweck | Pfad |
| --- | --- |
| Fortschritt + Einstellungen | `$XDG_DATA_HOME/linuxshell-academy/state.db` |
| Sandbox-Snapshots | `$XDG_DATA_HOME/linuxshell-academy/sandboxes/<lesson>_<task>.json` |
| Logs / fehlende Übersetzungen | `$XDG_STATE_HOME/linuxshell-academy/` |
| Inhalte (read-only) | `<install>/data/` oder `--data-dir` |

Die App schreibt ausschließlich dorthin — nie ins System, nie nach `$HOME`
außerhalb der XDG-Ordner.

---

## 3. Projektstruktur

```text
linuxshell-academy/
├── README.md                  # EN + DE: Zweck, Installation, Screenshots, Sicherheit
├── LICENSE                    # MIT (zu bestätigen)
├── pyproject.toml             # Metadaten, Deps, Entry-Point `linuxshell-academy`
├── PKGBUILD                   # Arch-Paket (ab M6)
├── .gitignore
├── docs/
│   ├── PLAN.md                # dieses Dokument
│   ├── ARCHITECTURE.md        # Details je Modul, Datenfluss, ADRs
│   ├── CONTENT_GUIDE.md       # wie man Lektionen/Befehle mehrsprachig schreibt
│   ├── SECURITY.md            # Bedrohungsmodell, Sandbox-Grenzen, Meldeweg
│   └── examples/lessons/      # 3 Beispiel-Lektionen (EN+DE), siehe §10
├── data/
│   ├── lessons/
│   │   ├── 01_basics/         # 01_what_is_a_shell.yaml, 02_prompt.yaml, ...
│   │   ├── 02_filesystem/     # 01_navigation.yaml, ...
│   │   ├── 03_files/          # mkdir/cp/mv/rm/cat ...
│   │   ├── 04_permissions/    # ls -l, chmod, chown, sudo
│   │   ├── 05_text/           # grep, pipes, redirection, sort, sed
│   │   ├── 06_processes/      # ps, kill, systemctl, journalctl, df/du
│   │   ├── 07_pacman/         # Simulation (§6.9)
│   │   ├── 08_shell/          # aliases, env, .bashrc, Skripte, Schleifen
│   │   └── 09_safety/         # Backups, Logs, Update-Routinen, „nie blind kopieren“
│   ├── commands/              # <name>.yaml, je Befehl eine Datei (EN+DE inline)
│   ├── translations/
│   │   ├── en/                # app.yaml, screens.yaml, feedback.yaml,
│   │   │                      # safety.yaml, settings.yaml, quiz.yaml, reference.yaml
│   │   └── de/                # identische Schlüssel, vollständig
│   ├── safety/
│   │   └── dangerous_patterns.yaml   # Muster + Erklärung „Warum gefährlich?“
│   ├── fixtures/
│   │   ├── arch_minimal.yaml  # simulierter Systembaum (/etc, /usr, /var …)
│   │   ├── learner_home.yaml  # /home/learner mit Beispieldateien
│   │   └── pacman_db.yaml     # Repos, Pakete, Abhängigkeiten, Cache
│   └── schemas/
│       └── lesson.schema.json # JSON Schema für Editor-Autovervollständigung
├── linuxshell_academy/
│   ├── __init__.py            # __version__
│   ├── __main__.py            # `python -m linuxshell_academy`
│   ├── cli.py                 # --lang, --data-dir, --validate, --list-lessons
│   ├── config.py              # XDG-Pfade, Defaults, Konstanten
│   ├── app.py                 # Textual App: Screens, Locale-Reactive, Theme
│   ├── i18n/
│   │   ├── localized.py       # LocalizedText-Wertobjekt + .get(locale)
│   │   ├── loader.py          # YAML laden, en-Basis + Locale-Overlay, Cache
│   │   └── translator.py      # t(key, **params), Fallback-Kette, Missing-Log
│   ├── content/
│   │   ├── models.py          # Lesson, Task, Check, Quiz, CommandEntry, Environment
│   │   ├── parser.py          # YAML → Modelle (mit Pfadangaben in Fehlern)
│   │   ├── validator.py       # Schema + Sprachparität + Referenzintegrität
│   │   └── repository.py      # Laden, Sortieren, Filtern, Suche, Caching
│   ├── sandbox/
│   │   ├── vfs.py             # virtuelles Dateisystem: Knoten, mode/uid/gid, Links
│   │   ├── fixtures.py        # deklarative Fixtures → VFS
│   │   ├── lexer.py           # Tokenizer: Quotes, Escapes, Globs, Variablen
│   │   ├── parser.py          # Pipes, Listen (&&/||/;), Redirections
│   │   ├── session.py         # cwd, env, History, run(), Snapshot/Restore
│   │   ├── policy.py          # Allowlist, „nicht verfügbar“-Antworten, Pfadgrenzen
│   │   ├── safety.py          # Gefahrenmuster-Erkennung + Erklärungstexte
│   │   ├── completion.py      # Tab-Completion, Ctrl+R-Suche
│   │   └── commands/
│   │       ├── registry.py    # Name → Handler, Metadaten (braucht VFS?)
│   │       ├── filesystem.py  # pwd cd ls mkdir touch cp mv rm rmdir ln stat file
│   │       ├── text.py        # cat head tail wc sort uniq cut grep sed echo tee
│   │       ├── permissions.py # chmod chown umask
│   │       ├── system.py      # ps kill df du free uname uptime diff find xargs
│   │       ├── tooling.py     # man whatis apropos history alias export which whereis
│   │       └── pacman_sim.py  # pacman, yay, paru, makepkg (Simulation)
│   ├── checker/
│   │   ├── results.py         # CheckResult, FailureReason (i18n-Schlüssel)
│   │   ├── checks.py          # Implementierung der Check-Typen (§4.4)
│   │   └── engine.py          # Task → alle Checks (UND) → Feedback
│   ├── storage/
│   │   ├── db.py              # sqlite3-Verbindung, PRAGMA user_version, Migrationen
│   │   ├── progress.py        # Lektion-/Aufgabenfortschritt, Versuche, Hinweise
│   │   ├── settings.py        # Sprache, Theme, Dichte, Schwierigkeitsfilter
│   │   └── snapshots.py       # VFS-Snapshots für „weiterüben“ und Reset
│   ├── ui/
│   │   ├── screens/           # home.py path.py lesson.py practice.py
│   │   │                      # reference.py quiz.py settings.py progress.py
│   │   │                      # safety.py (Warum gefährlich?), help.py
│   │   ├── widgets/           # practice_terminal.py path_tree.py task_list.py
│   │   │                      # feedback.py hint.py progress_header.py search.py
│   │   ├── messages.py        # LocaleChanged, TaskSolved, SandboxReset, …
│   │   ├── theme.tcss         # Styles + Breakpoints für schmale Terminals
│   │   └── keymap.py          # Bindings + lokalisierte Footer-Beschriftungen
│   └── utils/
│       ├── paths.py           # XDG-Auflösung, sichere Pfadnormalisierung
│       └── text.py            # Umbruch-/Kürzungshelfer für die TUI
└── tests/
    ├── conftest.py
    ├── test_i18n.py                   # Fallback, Platzhalter, Key-Abdeckung
    ├── test_content_parser.py         # Parser + Fehlerpfade
    ├── test_content_validation.py     # Schema, Sprachparität, Referenzen
    ├── test_vfs.py                    # VFS-Operationen, Rechte, Snapshots
    ├── test_lexer.py                  # Quotes, Globs, Pipes, Redirects
    ├── test_sandbox_commands.py       # Verhalten je Befehl
    ├── test_safety_policy.py          # Gefahrenmuster, Allowlist, Ausbruchsversuche
    ├── test_checker.py                # jeder Check-Typ, positive/negative Fälle
    ├── test_pacman_sim.py             # Suche/Install/Remove/Abhängigkeiten
    ├── test_storage.py                # Migrationen, Fortschritt, Reset
    ├── test_no_network.py             # Import-Scan: kein socket/urllib/requests
    └── test_ui_smoke.py               # Textual-Pilot: Screens starten, Sprache wechseln
```

**Warum Lektionen pro Modul-Ordner statt pro Lektion ein Ordner?** Eine
Lektion ist eine Datei, die beide Sprachen enthält (§4) — damit ist die
Sprachparität lokal prüfbar und eine Lektion bleibt ein Review-Objekt.
`data/lessons/dateisystem_01/en.yaml` + `de.yaml` splittet genau die
Information, die zusammengehört, und erzeugt doppelte Review-Diskussionen.

---

## 4. Datenmodell für mehrsprachige Lektionen

### 4.1 Konventionen

- **Lokalisierte Felder** sind immer Objekte mit `en` und `de`.
  `en` ist Pflicht, `de` ist für Release Pflicht (Validator erzwingt es im
  `--validate`-Lauf, Tests erzwingen es in CI).
- **Lokalisierte Listen** sind Objekte mit `en: [...]` und `de: [...]`.
- **Technisches bleibt Englisch:** Befehle, Flags, Pfade, Dateinamen, Code.
  Beispiel: `chmod 600 notes.txt` steht in beiden Sprachen identisch.
- **Keine Interpolation in Inhalten**, außer explizit erlaubten Platzhaltern
  (`{path}`, `{mode}`) in Feedback-Texten.
- Eine Lektion ist **eine Datei** mit beiden Sprachen, `schema_version: 1`.

### 4.2 Felder einer Lektion

| Feld | Typ | Pflicht | Zweck |
| --- | --- | --- | --- |
| `schema_version` | int | ja | Migration von Inhalten |
| `id` | str | ja | stabil, z. B. `filesystem_01` |
| `module` | str | ja | Ordner/Modul, z. B. `02_filesystem` |
| `order` | int | ja | Reihenfolge im Modul |
| `level` | enum | ja | `beginner` \| `intermediate` \| `advanced` |
| `estimated_minutes` | int | ja | Zeitangabe in der Auswahl |
| `prerequisites` | [str] | nein | Lektions-IDs, für Empfehlungen |
| `tags` | [str] | nein | Suche/Filter |
| `title` | L10n | ja | Titel |
| `summary` | L10n | ja | ein Satz für die Liste |
| `goals` | L10n-Liste | ja | Lernziele |
| `theory` | Liste `{heading?, body}` (L10n) | ja | kurze Abschnitte |
| `examples` | Liste `{command, explanation, output?}` | ja | Beispiele mit Erklärung |
| `common_mistakes` | L10n-Liste | nein | typische Fehler |
| `environment` | Objekt | ja | Fixture der Übungsumgebung (§6.3) |
| `simulation_note` | L10n | nein | Pflicht, wenn Befehle simuliert sind |
| `tasks` | Liste Task | ja | Aufgaben (§4.3) |
| `quiz` | Liste Quiz | nein | Wiederholungsfragen |
| `related_commands` | [str] | nein | Verweise ins Befehlslexikon |
| `archwiki` | Liste `{title, url}` | nein | weiterführende Links |

### 4.3 Aufgabe (Task)

```yaml
- id: task_2
  text: {en: "…", de: "…"}
  hint: {en: "…", de: "…"}            # ein Hinweis, gestaffelt abrufbar
  solution:
    commands: ["mkdir practice", "cd practice"]
    explanation: {en: "…", de: "…"}
  checks:                              # alle Bedingungen müssen erfüllt sein (UND)
    - type: current_directory_is
      path: "/home/learner/practice"
      fail_hint: {en: "…", de: "…"}    # optional, aufgabenspezifisch
```

Ein Task kann **mehrere Checks** haben. Das ist der Kern der Zustandsprüfung:
`mkdir` erzeugt das Verzeichnis *und* `cd` wechselt hinein — beides wird
unabhängig geprüft, jede Fehlermeldung nennt genau die offene Bedingung.

### 4.4 Check-Typen (MVP)

| Typ | Parameter | Prüft |
| --- | --- | --- |
| `command_executed` | `argv: [...]`, `match: exact\|contains` | wurde der Befehl (normalisiert) ausgeführt |
| `commands_in_order` | `sequence: [[...], [...]]` | Reihenfolge mehrerer Befehle |
| `current_directory_is` | `path` | `cwd` in der Sandbox |
| `path_exists` | `path`, `kind: dir\|file\|symlink` | Existenz und Typ |
| `path_absent` | `path` | wurde etwas entfernt |
| `permissions_are` | `path`, `mode: "600"`, `owner?`, `group?` | Rechte/Besitz |
| `file_contents` | `path`, `equals\|contains\|regex` | Dateiinhalt |
| `listing_equals` | `path`, `entries: [...]`, `hidden: include\|ignore` | Verzeichnisinhalt als Menge |
| `output_matches` | `pattern` (Regex), `stream`, `scope: last\|any` | Terminalausgabe |
| `exit_code_is` | `value` | Rückgabewert |
| `sim_state` | `area: pacman`, `field`, `package`, `value` | Simulationszustand |

Jeder Check liefert `CheckResult(ok, reason_code, params)`; `reason_code` ist
ein i18n-Schlüssel (`feedback.check.permissions_are.mode_mismatch`) mit
Parametern wie `{expected}`/`{found}`. Damit ist Feedback vollständig
zweisprachig und nicht im Code verdrahtet. Ein optionales `fail_hint` am Check
überschreibt den generischen Text.

### 4.5 Quiz

```yaml
quiz:
  - id: quiz_1
    question: {en: "…", de: "…"}
    options:
      - text: {en: "…", de: "…"}
        correct: true
      - text: {en: "…", de: "…"}
        correct: false
    explanation: {en: "…", de: "…"}
```

---

## 5. Lokalisierungssystem (i18n)

### 5.1 Dateien

```text
data/translations/en/app.yaml       # Titel, Menüs, Buttons, generische Labels
data/translations/en/screens.yaml   # Screen-spezifische Texte
data/translations/en/feedback.yaml  # Check-Fehler, Erfolgsmeldungen
data/translations/en/safety.yaml    # Warnungen, „Warum ist das gefährlich?“
data/translations/en/settings.yaml  # Einstellungsoptionen + Beschreibungen
data/translations/en/quiz.yaml      # Quiz-Rahmentexte (Fragen liegen in Lektionen)
data/translations/en/reference.yaml # Lexikon-Rahmentexte
                                   # de/ mit identischem Schlüsselsatz
```

Flache, verschachtelte Schlüssel mit Punktnotation:

```yaml
app:
  menu:
    lessons: "Lektionen"          # de/app.yaml
```

### 5.2 Auflösung und Fallback

1. `loader.py` lädt für jede Domain zuerst `en/<domain>.yaml`, dann
   `de/<domain>.yaml` und merged per **deep merge** (de gewinnt).
2. `Translator.t("app.menu.lessons")` sucht in der aktiven Sprache; fehlt der
   Schlüssel, wird `en` verwendet; fehlt er dort auch, wird der Schlüssel in
   der UI als `⟨app.menu.lessons⟩` markiert und in
   `$XDG_STATE_HOME/linuxshell-academy/missing_i18n.log` protokolliert.
3. Parameter: `t("feedback.created", path="/home/learner/practice")` über
   `str.format_map` mit `SafeFormatDict` (fehlender Parameter → Platzhalter
   bleibt sichtbar statt Crash).
4. Inhalte (Lektionen, Befehle) nutzen `LocalizedText.get(locale)` mit
   derselben Kette `de → en`.

### 5.3 Laufzeit-Sprachwechsel

- `App` hält einen `Translator` und ein `reactive locale`.
- Änderung in den Einstellungen → `settings.set_locale()` →
  `Translator.set_locale()` → `post_message(LocaleChanged())`.
- Screens reagieren mit `refresh(recompose=True)`; Lektionsinhalte werden aus
  denselben Modellen mit neuer Locale neu gerendert (kein Neustart).
- Persistiert wird die Locale in `state.db` (`settings`-Tabelle).

### 5.4 Qualitätssicherung der Übersetzungen

- `pytest`-Test: **Schlüsselparität** `en` ↔ `de` (Menge identisch).
- Test: **Key-Abdeckung** — Regex-Scan über `ui/**` und `checker/**` auf
  `t("…")`-Literale; jeder gefundene Schlüssel muss in `en` existieren.
- Test: **Inhalts-L10n** — jedes L10n-Feld jeder Lektion/Befehls hat `en`
  und `de`, Listen haben gleiche Länge.
- `linuxshell-academy --validate` prüft dasselbe zur Laufzeit und gibt eine
  nach Datei/Zeile sortierte Fehlerliste aus (für Beitragende).
- Platzhalter-Parität: `{path}` in `en` muss auch in `de` vorkommen.

### 5.5 Was **nicht** übersetzt wird

Befehle (`pacman -Syu`), Flags (`-r`), Pfade (`/etc/pacman.conf`), Dateinamen,
Codeblöcke, Paketnamen, Ausgaben der simulierten Tools. In Erklärungen darf
`de` diese Begriffe in Kasus einbetten, sie bleiben aber unverändert.

**Terminal-Font:** Schriftart/-größe gehören dem Terminal-Emulator, nicht der
App. Stattdessen bietet „Darstellung“: Theme (Textual-Themes + eigene
Paletten), Dichte (`comfortable`/`compact`), Glyphen (`unicode`/`ascii`) und
eine Umschaltoption für reduzierte Farben. Das erfüllt „Terminal-Font,
Farbschema“ sinnvoll statt vorzutäuschen, die App könne die Schrift setzen.

---

## 6. Sichere Übungsumgebung

### 6.1 Bedrohungsmodell

| Risiko | Bewertung | Gegenmaßnahme |
| --- | --- | --- |
| Lernender tippt `rm -rf /` | hoch (Lernkontext) | nie echte Shell; Emulator + Policy |
| Kopiert Befehl aus dem Netz falsch | hoch | Warnung + „Warum gefährlich?“-Erklärung |
| App zerstört Nutzerdaten | hoch | Schreibzugriff nur in XDG-Ordnern |
| Ausbruch aus der Sandbox | kritisch | kein `subprocess` mit Nutzereingabe, Pfadnormalisierung |
| Rechteausweitung | kritisch | kein Root, `sudo` nur simuliert/erklärt |
| Netzwerkabfluss | mittel | keine Netzwerk-Imports, Test erzwingt das |
| Fehlende Prüfaussage (falsches „richtig“) | mittel | Checks gegen VFS-Zustand, Tests je Check-Typ |

### 6.2 Grundentscheidung: emulierte Shell statt echtem Prozess

Die Übungsumgebung ist ein **in Python implementierter, POSIX-naher
Interpreter über einem virtuellen Dateisystem (VFS)**. Nutzereingaben werden
tokenisiert, geparst (Pipes, `&&`/`||`/`;`, Redirects) und von internen
Befehls-Handlern ausgeführt. Es gibt **keinen** Codepfad, in dem Nutzereingaben
an `subprocess`, `os.system`, `eval` oder `exec` gehen.

Vorteile: mathematisch sicher, ohne Root lauffähig, offline, deterministisch
(testbar), volle Kontrolle über `mode`/`uid`/`gid` (Rechte-Lektionen ohne
`sudo`), jederzeit snapshottbar und zurücksetzbar, Prüfung gegen echten
Zustand statt Stringvergleich.

Preis: Es ist nicht `bash`. Das wird in der UI **klar kommuniziert**
(„Übungsumgebung (simuliert)“ im Panel-Titel, `simulation_note` in Lektionen,
Verweis „auf deinem System: …“) — Ehrlichkeit ist Teil des Lernziels.

### 6.3 Fixtures und Zustand

```yaml
environment:
  base: learner_home            # data/fixtures/learner_home.yaml
  cwd: /home/learner
  entries:
    - {path: /home/learner/projects, kind: dir}
    - {path: /home/learner/notes.txt, kind: file, content: "hello\n", mode: "0644"}
    - {path: /home/learner/bin/deploy.sh, kind: file, content: "#!/bin/sh\n", mode: "0700"}
```

- Basis-Fixtures liefern einen realistischen, **read-only** simulierten
  Systembaum (`/usr`, `/etc`, `/var/log`, `/tmp`).
- Schreibbar ist nur der Übungsbereich (Default `/home/learner`).
- Snapshots (JSON) erlauben „Weiterüben“ nach Neustart und gezieltes
  `Reset practice environment` je Aufgabe oder Lektion.
- Jede Lektion startet deterministisch: gleiche Fixture, gleicher Zustand —
  Voraussetzung für reproduzierbares Feedback und stabile Tests.

### 6.4 Policy-Schicht

1. **Allowlist:** nur implementierte Befehle sind ausführbar. Nicht
   implementierte Befehle antworten erklärend („In dieser Übung nicht
   verfügbar. Auf deinem System: `htop` zeigt Prozesse interaktiv.“) statt
   `command not found`.
2. **Pfadgrenzen:** `..`-Ausbrüche werden normalisiert und am VFS-Root
   abgeschnitten; absolute Pfade außerhalb des simulierten Baums sind
   read-only.
3. **Keine Privilegien:** `sudo` ist ein Simulationsbefehl, der die
   Sicherheitslektion erklärt (was `sudo` tut, warum `sudo rm -rf` gefährlich
   ist) — es gibt keine Rechteausweitung.
4. **Interaktive Tools:** `less` wird zum echten Pager-Overlay der App;
   `nano`/`vim`/`top`/`htop` sind geführte, klar markierte Simulationen
   (Tastenübersicht + Beispielansicht), keine echten Editoren.
5. **Ressourcenlimits:** VFS-Größenlimits, Rekursionstiefe, Output-Cap pro
   Befehl (verhindert Endlosschleifen/Flash-Mobs in der TUI).

### 6.5 Gefahrenmuster & „Warum ist dieser Befehl gefährlich?“

`data/safety/dangerous_patterns.yaml` (datengetrieben, zweisprachig):

```yaml
- id: rm_root
  pattern: 'rm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(/|/\*)\s*$'
  severity: critical
  title: {en: "Deleting the root filesystem", de: "Löschen des Wurzeldateisystems"}
  why:
    en: "rm -rf / would delete every file …"
    de: "rm -rf / würde jede Datei löschen …"
  safer: {en: "…", de: "…"}
```

- Prüfung **vor** der Ausführung, in jeder Eingabe (auch in Pipes/Skripten).
- Bei Treffer: Warnbanner, Erklärung, sicherere Alternative, Bestätigung nötig
  — in der Simulation wird der Befehl **nicht** ausgeführt.
- Abgedeckt: `rm -rf /`, `mkfs.*` auf Geräten, `dd` mit `of=/dev/*`,
  `chmod -R 777 /`, `chown -R` auf Systempfaden, `> /dev/sda`,
  `pacman -Rdd`, `systemctl disable/mask` kritischer Units, `:(){ :|:& };:`,
  `curl … | sh`, `mv /* /dev/null`.
- Zusätzlich ein Lexikon-Eintrag pro Muster, damit die Erklärung auch
  nachschlagbar ist (nicht nur im Fehlerfall).

### 6.6 Warum kein Container im MVP

`docker`/`podman` scheiden für den Offline-MVP aus: Image-Downloads
(Netzwerk), Daemon/Root-Abhängigkeiten, hunderte MB Footprint, langsame
Startzeiten und keine Garantie, dass `pacman` dort sinnvoll übbar ist.
`bubblewrap` wäre die naheliegende echte Sandbox (user namespaces, tmpfs-Root,
`--unshare-net`, `--ro-bind`), bleibt aber eine **optionale zweite Engine**
ab v0.4 hinter demselben `Executor`-Interface. `proot`/`fakechroot` sind
langsamer und fehleranfälliger; `firejail` ist setuid-lastig. Der MVP gewinnt
mehr Sicherheit und Determinismus mit dem Emulator als jede Container-Lösung.

### 6.7 Grenzen des Emulators (bewusst und dokumentiert)

Nicht unterstützt: Hintergrundprozesse/Jobkontrolle über einfache Fälle
hinaus, echte Signalsemantik, `chroot`, Gerätedateien, Mounts, Kernelzustand,
Netzwerk, benutzerdefinierte Binaries. Diese Themen werden **erklärt und
simuliert**, nicht ausgeführt. `SECURITY.md` und jede betroffene Lektion sagen
das ausdrücklich.

### 6.8 Einziger externer Prozess: `man`

Die Offline-Hilfe darf echte Manpages lesen — read-only und ohne Shell:

```python
subprocess.run(["man", "--nh", "--nj", "-P", "cat", name],
               env={**os.environ, "MANPAGER": "cat", "MANWIDTH": "78"},
               capture_output=True, text=True, timeout=3, check=False)
```

Kein Shell-String, feste Argumentliste, Timeout, Ausgabe wird nur angezeigt.
Fehlt `man` oder die Seite, greift der gebündelte Kurztext aus
`data/commands/`. Ein Setting kann die Nutzung echter Manpages abschalten.

### 6.9 Pacman-Modul als Simulation

Simuliert wird ein Paketmanager mit **eigener Zustandsdatenbank**
(`data/fixtures/pacman_db.yaml`): Repos, Pakete mit Version/Abhängigkeiten,
installierte Pakete, Cache-Größe, Orphans, Hooks. Der Simulator versteht
`-Sy`, `-Syu`, `-S`, `-Ss`, `-Q`, `-Qi`, `-R`, `-Rns`, `-Sc`, `-Qtd` und
bildet realistische Ausgaben nach (inklusive „partial upgrade“-Warnungen,
Abhängigkeitsfehlern und `-Rns`-Schutz).

Damit lernbar, ohne das System anzufassen: Suche → Installation →
Abhängigkeitskonflikt → Entfernen mit `-Rns` → Cache leeren → Orphans finden.
`yay`/`paru`/`makepkg` werden als **AUR-Konzept** simuliert (Risiken: fremde
PKGBUILDs, `makepkg` nie als Root, keine blinden `curl | sh`-Muster).
Jede Pacman-Lektion trägt `simulation_note`: „Diese Umgebung simuliert pacman.
Auf deinem System brauchst du `sudo pacman …`.“

---

## 7. MVP-Umfang (v0.1.0)

**Enthalten**

1. Textual-App mit Screens: Home, Lernpfad, Lektion, Übung, Lexikon, Quiz,
   Einstellungen, Fortschritt, Sicherheits-Erklärung, Hilfe.
2. i18n EN/DE vollständig, Sprachwechsel zur Laufzeit, persistiert, Fallback.
3. 10 Lektionen aus Modulen 1–4 (Basics, Filesystem, Dateien, Rechte),
   je mit Theorie, Beispielen, 3–4 Aufgaben, Hinweisen, Quiz.
4. Sandbox-Interpreter mit ~25 Befehlen: `pwd cd ls mkdir touch cp mv rm rmdir
   ln cat less head tail wc sort uniq cut grep sed(basis) echo tee chmod chown
   man whatis apropos history alias export which find ps df du uname stat file`.
5. Checker mit den 11 Check-Typen aus §4.4, zustandsbasiert, zweisprachiges
   Feedback mit spezifischen Fehlergründen.
6. Sicherheitsschicht: Allowlist, Gefahrenmuster mit Erklärung, Reset der
   Übungsumgebung, keine Root-/Netzwerkpfade.
7. Fortschritt in SQLite inkl. Versuche, gelöste Aufgaben, Hinweisnutzung,
   Lernpfad-Übersicht, Reset (global und je Lektion).
8. Einstellungen: Sprache, Theme, Dichte, Glyphen, Schwierigkeitsfilter,
   Manpage-Nutzung an/aus.
9. Befehlslexikon mit 20 Befehlen (EN/DE), Suche, Verweis auf `man`/ArchWiki.
10. Tests: i18n, Parser/Validator, VFS, Lexer, Befehle, Checker, Safety,
    Storage, UI-Smoke, „kein Netzwerk“.
11. README (EN/DE) mit Installation (venv/pipx, später PKGBUILD), Screenshots,
    Sicherheitshinweis.

**Bewusst nicht im MVP**

Echter Container/bwrap-Modus · >10 Lektionen · vollständige 70-Befehl-Referenz ·
`awk`/`xargs`/`sed`-Vollausbau · Fortschritts-Export/Zertifikat · weitere
Sprachen · GTK-Client · eigener Paket-Installer · Themes-Editor.

**Abnahmekriterien v0.1.0**

- App startet offline, ohne Netzwerkzugriff, ohne Root.
- Ein kompletter Lernpfad (10 Lektionen) ist EN und DE durchspielbar.
- Kein Befehl führt zu einer Änderung außerhalb der XDG-Ordner (Test +
  manuelle Prüfung).
- `pytest` grün, `--validate` fehlerfrei für alle Inhalte.
- Sprachwechsel mitten in einer Lektion ohne Neustart.
- Zwei aufeinanderfolgende Starts zeigen identischen Fortschritt.

---

## 8. Roadmap

Reihenfolge folgt der vorgegebenen Entwicklungsreihenfolge; jeder Meilenstein
endet mit lauffähigem, getestetem Zustand.

| # | Meilenstein | Inhalt | Fertig, wenn |
| --- | --- | --- | --- |
| M0 | Freigabe | dieser Plan, Beispiel-Lektionen | du bestätigst Scope + offene Fragen (§12) |
| M1 | Gerüst + i18n | `pyproject`, `app.py`, Theme, Navigation, `Translator`, Settings-DB, Sprachwechsel | App startet, zwei Screens, Sprache umschaltbar und persistent |
| M2 | Inhalts-Pipeline | Modelle, Parser, Validator, Repository, JSON Schema, `--validate` | die 3 Beispiel-Lektionen laden validiert; Fehlermeldungen mit Pfad |
| M3 | Sandbox-Kern | VFS, Fixtures, Lexer/Parser, Session, Policy, 10 Befehle | `cd/ls/mkdir/cat` funktionieren über Snapshots, Reset wirkt |
| M4 | Checker | Check-Typen, Engine, Feedback-Schlüssel, Task-Status | Zustandsprüfung + gezielte Fehlermeldungen in EN/DE |
| M5 | UI-Kernloop | Lernpfad → Lektion → Übung → Prüfen → Weiter, Fortschrittsanzeige | eine Lektion end-to-end spielbar |
| M6 | Inhalte I | 10 Lektionen (Module 1–4), 20 Lexikon-Befehle, Safety-Muster | alle Inhalte validiert, Paritätstests grün |
| M7 | Pacman-Sim + Rest | Simulator, Modul-7-Lektionen, Lexikon-Ausbau, Fehler-Feinschliff | Pacman-Lektion spielbar, Simulation klar gekennzeichnet |
| M8 | Härtung + Paket | Tests komplett, `PKGBUILD`, README EN/DE, `SECURITY.md`, Demo-Daten | `makepkg -si` installiert, App startet aus Paket |
| v0.2 | Inhalte II | Module 5–9 vollständig, 60+ Befehle, Quiz-Bank | vollständiger Lernpfad |
| v0.3 | Komfort | Fortschritts-Export, Suche über Inhalte, Wiederholungsmodus | — |
| v0.4 | optionale echte Sandbox | `BwrapExecutor` hinter demselben Interface, Fallback auf Emulator | Sandbox-Modus opt-in und dokumentiert |

---

## 9. Risiken und Lösungen

| Risiko | Wirkung | Lösung |
| --- | --- | --- |
| Emulator weicht von bash ab, Lernende sind überrascht | Vertrauensverlust | klare Kennzeichnung, „auf deinem System“-Hinweise, dokumentierte Grenzen, Tests gegen reale Ausgaben |
| Ein Nutzer erwartet echtes `pacman` | Frust | Simulation sichtbar labeln, echte Befehle zeigen, Update-Lektion verweist auf eigenes System |
| Sicherheitslücke durch spätere „echte“ Ausführung | kritisch | Executor-Interface, kein `subprocess` mit Nutzereingabe, Review-Checkliste, Test auf verbotene Imports/Calls |
| Inhaltsmenge (70 Lektionen × 2 Sprachen) wird zum Projektkiller | Verzögerung | MVP auf 10 Lektionen begrenzt, `CONTENT_GUIDE.md`, Paritätstests, Inhalte als eigene PRs |
| Übersetzungsdrift | Qualität | Schlüsselparitätstest, `--validate`, Platzhalterprüfung, `de` als Release-Blocker |
| Textual-Version ändert API | Wartung | Versionsbereich pinnen, `Pilot`-Smoke-Tests, nur stabile Widgets |
| Interaktive Tools (`vim`, `htop`) nicht abbildbar | Erwartung | als Simulation/Tour umsetzen und kennzeichnen, echte Nutzung empfehlen |
| Falsch-positive Prüfungen (Aufgabe „gelöst“, obwohl nicht) | Lernschaden | Checks gegen VFS-Zustand, Negativtests je Check-Typ, Aufgabe mit Alternativlösungen testen |
| `chmod`/`chown`-Lektionen brauchen Root | Blockade | VFS modelliert `mode`/`uid`/`gid` frei — keine Privilegien nötig |
| Schmale Terminals / kleine Fonts | Unbenutzbarkeit | Breakpoints, Sidebar als Overlay, `ascii`-Glyphen, Dichte-Setting, Test bei 80×24 |
| SQLite-Schemaänderungen | Datenverlust | `PRAGMA user_version` + sequentielle Migrationen, Tests je Migration |
| Paketierung (Arch vs. PyPI-Versionen) | Installationsprobleme | minimale Deps, `python-textual`/`python-yaml` aus `extra`, PKGBUILD mit Bereichsangaben |
| Nutzerdaten versehentlich im Repo | Datenschutz | alles unter XDG, `.gitignore`, keine Telemetrie, Test auf Dateizugriffe außerhalb erlaubter Pfade |

---

## 10. Beispiel-Lektionen

Liegen als valide YAML-Dateien in `docs/examples/lessons/` und sind als
Startinhalt für M2/M6 gedacht:

| Datei | Modul / Level | Zeigt |
| --- | --- | --- |
| `filesystem_01.yaml` | 02 Filesystem, beginner | `pwd`/`cd`/`ls`, `cwd`- und `command_executed`-Checks, `ls -a` gegen versteckte Datei |
| `permissions_01.yaml` | 04 Permissions, intermediate | `ls -l` lesen, `chmod` oktal und symbolisch, `permissions_are`, Quiz zu `rw-r--r--` |
| `pacman_01.yaml` | 07 Pacman, beginner | Simulation: `-Ss`, `-S`, `-Qi`, `sim_state`, `simulation_note`, Partial-Upgrade-Warnung im Quiz |

Alle drei enthalten beide Sprachen, Fixtures, Hinweise, `fail_hint`,
`solution`, `archwiki`-Verweise und typische Fehler.

---

## 11. Empfehlung: was zuerst gebaut wird

**v0.1 „Walking Skeleton“ (M1–M5) mit genau einer Lektion end-to-end.**

Begründung: Der riskanteste Teil ist nicht die UI, sondern die Kette
*Lektion → Fixture → Emulator → Zustandsprüfung → zweisprachiges Feedback*.
Wenn diese Kette mit **einer** Lektion (`filesystem_01`) vollständig
funktioniert, ist alles Weitere Content- und UI-Arbeit mit bekanntem Risiko.
Deshalb: erst Gerüst + i18n, dann Sandbox + Checker, dann eine Lektion komplett,
dann auf 10 Lektionen skalieren, dann Pacman-Simulation.

Konkret erste Lieferung nach Freigabe:
`pyproject.toml`, `app.py` mit Home/Lernpfad/Settings, `Translator` + beide
Sprachdateien, SQLite-Settings, `vfs.py`/`session.py` mit `pwd`/`cd`/`ls`,
`checker` für `command_executed` + `current_directory_is`, `filesystem_01`
spielbar, Tests für i18n/VFS/Checker.

---

## 12. Offene Entscheidungen (bitte bestätigen)

1. **Sandbox-Engine:** emulierter Interpreter (empfohlen, §6.2) statt echter
   Shell/Container. Bestätigen?
2. **Inhaltslayout:** eine bilinguale Datei pro Lektion (empfohlen) statt
   `en.yaml`/`de.yaml` pro Lektion. Bestätigen?
3. **Erste Ausbaustufe:** 10 Lektionen aus Modulen 1–4 im MVP (empfohlen),
   Module 5–9 in v0.2. Einverstanden?
4. **Lizenz:** MIT? Und welcher Autorname/Namespace für `pyproject.toml`
   und `PKGBUILD`?
5. **Auslieferung:** `pipx`/venv aus dem Repo plus `PKGBUILD` (empfohlen) —
   oder ausschließlich AUR-fertiges Paket?
6. **„Terminal-Font“:** als Theme/Dichte/Glyphen-Setting umsetzen (empfohlen,
   §5.5) statt Schriftart in der App. Einverstanden?
