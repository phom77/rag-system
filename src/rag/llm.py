"""OpenAI-compatible chat-completions client."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from rag.config import LLMConfig


class LLMError(Exception):
    """Raised when calling or parsing an LLM chat completion fails."""


@dataclass(frozen=True)
class ChatMessage:
    """Single chat message sent to ``POST /chat/completions``."""

    role: str
    content: str


class ChatLLM(Protocol):
    """Minimal chat-completion interface implemented by providers and test doubles."""

    @property
    def model(self) -> str: ...

    def complete(self, messages: Sequence[ChatMessage]) -> str: ...


class OpenAICompatibleLLM:
    """Calls ``POST /chat/completions`` on an OpenAI-compatible endpoint."""

    def __init__(self, config: LLMConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=config.timeout)

    @property
    def model(self) -> str:
        return self._config.model

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenAICompatibleLLM:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def complete(self, messages: Sequence[ChatMessage]) -> str:
        items = list(messages)
        if not items:
            raise ValueError("messages must not be empty")

        endpoint = f"{self._config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        }
        if self._config.api_key:
            headers["Authorization"] = f"Bearer {self._config.api_key}"

        payload = {
            "model": self._config.model,
            "messages": [{"role": m.role, "content": m.content} for m in items],
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
        }

        try:
            response = self._client.post(endpoint, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed ({type(exc).__name__})") from exc

        if response.status_code >= 400:
            raise LLMError(f"LLM endpoint returned HTTP {response.status_code}")

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMError("LLM endpoint returned invalid JSON") from exc

        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices:
            raise LLMError("LLM response is missing choices")

        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM response choice is missing non-empty message content")

        return content
