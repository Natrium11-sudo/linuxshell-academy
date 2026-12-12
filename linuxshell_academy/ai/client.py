"""Minimal client for OpenAI-compatible chat APIs.

This is deliberately the only module in the package that imports network code.
It uses the standard library, so the app keeps its two runtime dependencies, and
it is only used when the user enabled the assistant and configured a model.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

DEFAULT_BASE_URL = "https://api.openai.com/v1"

#: Answers are shown in the practice shell, so keep them readable.
MAX_ANSWER_CHARS = 8000

#: ``transport(url, body, headers, timeout) -> response text``.
Transport = Callable[[str, bytes, dict[str, str], float], str]


class AIError(RuntimeError):
    """The request could not be made or the answer was unusable."""


@dataclass(frozen=True)
class AIConfig:
    base_url: str = DEFAULT_BASE_URL
    model: str = ""
    api_key: str = ""
    timeout: float = 60.0
    temperature: float = 0.2

    @property
    def ready(self) -> bool:
        return bool(self.base_url.strip() and self.model.strip())

    def endpoint(self) -> str:
        """``/chat/completions`` below the configured base URL."""
        base = self.base_url.strip().rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"


def http_transport(url: str, body: bytes, headers: dict[str, str], timeout: float) -> str:
    """POST to the API and return the raw response body."""
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https URL
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()[:300]
        raise AIError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise AIError(f"connection failed: {exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise AIError(str(exc)) from exc


def _content_of(message: Mapping[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, Mapping):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return ""


def message_content(data: Any) -> str:
    """Extract the answer from the common response shapes."""
    if not isinstance(data, Mapping):
        return ""
    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, Mapping):
            message = first.get("message")
            if isinstance(message, Mapping):
                text = _content_of(message)
                if text:
                    return text
            completion = first.get("text")
            if isinstance(completion, str):
                return completion
    for key in ("message", "response", "answer"):
        value = data.get(key)
        if isinstance(value, Mapping):
            text = _content_of(value)
            if text:
                return text
        if isinstance(value, str) and value.strip():
            return value
    return ""


class AIClient:
    """Chat completions against any OpenAI-compatible endpoint."""

    def __init__(self, config: AIConfig, *, transport: Transport | None = None) -> None:
        self.config = config
        self._transport = transport or http_transport

    def chat(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        max_tokens: int = 2000,
        temperature: float | None = None,
    ) -> str:
        if not self.config.ready:
            raise AIError("no model configured")
        payload = {
            "model": self.config.model,
            "messages": [dict(message) for message in messages],
            "temperature": self.config.temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "linuxshell-academy",
        }
        if self.config.api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"
        raw = self._transport(
            self.config.endpoint(),
            json.dumps(payload).encode("utf-8"),
            headers,
            self.config.timeout,
        )
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise AIError("the API did not return JSON") from exc
        content = message_content(data).strip()
        if not content:
            raise AIError("the API returned an empty answer")
        return content[:MAX_ANSWER_CHARS]
