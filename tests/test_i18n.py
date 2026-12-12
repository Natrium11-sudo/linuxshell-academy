"""Translation system: parity, fallback, placeholders, coverage."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from linuxshell_academy.config import LOCALES
from linuxshell_academy.i18n.loader import load_all, missing_keys
from linuxshell_academy.i18n.translator import TranslationError, Translator

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_english_and_german_have_the_same_keys(data_dir: Path) -> None:
    english = load_all(data_dir, "en")
    for locale in LOCALES:
        other = load_all(data_dir, locale)
        assert missing_keys(english, other) == [], f"{locale} is missing keys"
        assert missing_keys(other, english) == [], f"{locale} has extra keys"


def test_placeholder_parity(data_dir: Path) -> None:
    english = load_all(data_dir, "en")
    for locale in LOCALES:
        other = load_all(data_dir, locale)
        for key, template in english.items():
            expected = set(re.findall(r"\{(\w+)\}", template))
            found = set(re.findall(r"\{(\w+)\}", other.get(key, "")))
            if not expected and not found:
                continue
            assert expected == found, f"{locale}:{key} placeholders differ: {found} != {expected}"


def test_translation_and_fallback(translator: Translator) -> None:
    assert translator.t("app.menu.lessons") == "Lessons"
    translator.set_locale("de")
    assert translator.t("app.menu.lessons") == "Lektionen"
    translator.set_locale("en")


def test_missing_key_is_marked_and_logged(translator: Translator) -> None:
    translator.set_locale("de")
    assert translator.t("does.not.exist") == "⟨does.not.exist⟩"
    assert "does.not.exist" in translator.missing_keys
    translator.set_locale("en")


def test_missing_german_key_falls_back_to_english(tmp_path: Path) -> None:
    data = tmp_path / "data"
    (data / "translations" / "en").mkdir(parents=True)
    (data / "translations" / "de").mkdir(parents=True)
    (data / "translations" / "en" / "app.yaml").write_text('app:\n  title: "Hello"\n', encoding="utf-8")
    (data / "translations" / "de" / "app.yaml").write_text("app: {}\n", encoding="utf-8")
    translator = Translator(data, "de")
    assert translator.t("app.title") == "Hello"


def test_placeholders_are_formatted(translator: Translator) -> None:
    assert translator.t("lesson.minutes", minutes=12) == "12 min"
    translator.set_locale("de")
    assert translator.t("lesson.minutes", minutes=12) == "12 Min."
    translator.set_locale("en")


def test_unsupported_locale_is_rejected(translator: Translator) -> None:
    with pytest.raises(TranslationError):
        translator.set_locale("fr")


def test_sources_do_not_contain_hardcoded_ui_strings() -> None:
    """Every `t("...")`/`tr("...")` literal must exist in the English bundle."""
    english = load_all(PROJECT_ROOT / "data", "en")
    pattern = re.compile(r'\b(?:tr|t)\(\s*"([a-z][A-Za-z0-9_.]+)"')
    used: set[str] = set()
    for path in (PROJECT_ROOT / "linuxshell_academy").rglob("*.py"):
        used.update(pattern.findall(path.read_text(encoding="utf-8")))
    missing = sorted(key for key in used if key not in english)
    assert missing == [], f"missing translation keys: {missing}"
