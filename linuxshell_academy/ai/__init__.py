"""Optional AI assistant: answers questions and writes new lessons.

Everything in this package is opt-in. The rest of the app works without it, and
``ai/client.py`` is the only module that can open a network connection.
"""

from __future__ import annotations

from .client import AIClient, AIConfig, AIError
from .service import AIService

__all__ = ["AIClient", "AIConfig", "AIError", "AIService"]
