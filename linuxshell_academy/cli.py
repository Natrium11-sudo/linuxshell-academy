"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, config
from .content.repository import ContentRepository
from .content.validator import validate_content
from .i18n.loader import BundleError, load_all, missing_keys


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linuxshell-academy",
        description="Offline terminal learning app for Arch Linux.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data-dir", type=Path, help="content directory (default: bundled data)")
    parser.add_argument("--db", type=Path, help="progress database (default: XDG data dir)")
    parser.add_argument(
        "--lang",
        choices=config.LOCALES,
        help="interface language for this run (also stored as the new default)",
    )
    parser.add_argument("--validate", action="store_true", help="validate all content and exit")
    parser.add_argument("--list-lessons", action="store_true", help="list lesson ids and titles")
    parser.add_argument(
        "--export",
        type=Path,
        metavar="FILE",
        help="write lesson/task/quiz progress as JSON and exit",
    )
    parser.add_argument(
        "--import",
        dest="import_file",
        type=Path,
        metavar="FILE",
        help="merge a progress JSON file into the database and exit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.export or args.import_file:
        return _transfer_progress(args)
    try:
        data_dir = args.data_dir or config.data_dir()
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2

    if args.validate:
        return _validate(data_dir)

    if args.list_lessons:
        repository = ContentRepository(data_dir)
        for lesson in repository.lessons:
            systems = ",".join(lesson.systems) if lesson.systems else "all"
            print(f"{lesson.id:<20} {lesson.level:<12} {lesson.title.get('en')}  [{systems}]")
        if repository.errors:
            for error in repository.errors:
                print(f"error: {error}", file=sys.stderr)
            return 1
        return 0

    from .app import LinuxShellApp

    try:
        app = LinuxShellApp(data_dir, db_path=args.db, locale=args.lang)
    except BundleError as exc:
        print(f"translation error: {exc}", file=sys.stderr)
        return 2
    app.run()
    return 0


def _transfer_progress(args: argparse.Namespace) -> int:
    """Export or import progress without starting the UI."""
    from .storage.backup import export_progress, import_progress
    from .storage.db import Database

    try:
        database = Database(args.db or config.database_path())
    except OSError as exc:
        print(f"cannot open progress database: {exc}", file=sys.stderr)
        return 2
    try:
        if args.export:
            counts = export_progress(database, args.export)
            print(
                f"Exported {counts['lessons']} lessons, {counts['tasks']} tasks and "
                f"{counts['quizzes']} quiz results to {args.export}"
            )
        else:
            counts = import_progress(database, args.import_file)
            print(
                f"Imported {counts['lessons']} lessons, {counts['tasks']} tasks and "
                f"{counts['quizzes']} quiz results from {args.import_file}"
            )
    except (OSError, ValueError) as exc:
        print(f"progress error: {exc}", file=sys.stderr)
        return 2
    finally:
        database.close()
    return 0


def _validate(data_dir: Path) -> int:
    issues = validate_content(data_dir)
    try:
        english = load_all(data_dir, "en")
        for locale in config.LOCALES:
            if locale == "en":
                continue
            for key in missing_keys(english, load_all(data_dir, locale)):
                print(f"[warning] translations/{locale}: missing key '{key}'")
    except BundleError as exc:
        print(f"[error] {exc}")
        return 1
    for issue in issues:
        print(issue)
    errors = [issue for issue in issues if issue.severity == "error"]
    if errors:
        print(f"\n{len(errors)} error(s), {len(issues) - len(errors)} warning(s)")
        return 1
    print(f"Content valid: {len(issues)} note(s), 0 errors.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
