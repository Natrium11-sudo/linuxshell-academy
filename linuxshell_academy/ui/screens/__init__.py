"""Screens of the application."""

from __future__ import annotations

from .base import AppScreen
from .help import HelpScreen
from .home import HomeScreen
from .language import LanguageScreen
from .lesson import LessonScreen
from .path import PathScreen
from .practice import PracticeScreen
from .progress import ProgressScreen
from .quiz import QuizScreen
from .reference import ReferenceScreen
from .safety import ConfirmScreen, SafetyScreen
from .settings import SettingsScreen

__all__ = [
    "AppScreen",
    "ConfirmScreen",
    "HelpScreen",
    "HomeScreen",
    "LanguageScreen",
    "LessonScreen",
    "PathScreen",
    "PracticeScreen",
    "ProgressScreen",
    "QuizScreen",
    "ReferenceScreen",
    "SafetyScreen",
    "SettingsScreen",
]
