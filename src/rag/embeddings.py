"""OpenAI-compatible embedding client and OpenSearch field-naming helpers."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Protocol

import httpx

from rag.config import EmbeddingConfig


class EmbeddingError(Exception):
    """Raised when calling or validating an embedding service fails."""


class Embedder(Protocol):
    """Minimal interface implemented by embedding providers and test doubles."""

    @property
    def model(self) -> str: ...

    @property
    def dimension(self) -> int | None: ...

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...


def normalize_model_name(model_name: str) -> str:
    """Convert an embedding model name to a safe OpenSearch field-name suffix."""
    normalized = model_name.strip().lower()
    for ch in ("-", ":", "/", "."):
        normalized = normalized.replace(ch, "_")
    normalized = "".join(c if c.isalnum() or c == "_" else "_" for c in normalized)
    while "__" in normalized:
        normalized = normalized.replace("__", "_")
    normalized = normalized.strip("_")
    if not normalized:
        raise EmbeddingError(f"cannot normalize empty embedding model name: {model_name!r}")
    return normalized


def embedding_field_name(model_name: str) -> str:
    """Return the OpenSearch ``knn_vector`` field name for ``model_name``."""
    return f"chunk_embedding_{normalize_model_name(model_name)}"


class OpenAICompatibleEmbedder:
    """Calls ``POST /embeddings`` on an OpenAI-compatible endpoint (e.g. Kaggle proxy)."""

    def __init__(self, config: EmbeddingConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=config.timeout)

    @property
    def model(self) -> str:
        return self._config.model

    @property
    def dimension(self) -> int | None:
        return self._config.dimension

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenAICompatibleEmbedder:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        items = list(texts)
        if not items:
            return []

        endpoint = f"{self._config.base_url.rstrip('/')}/embeddings"
        headers = {
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        }
        if self._config.api_key:
            headers["Authorization"] = f"Bearer {self._config.api_key}"

        vectors: list[list[float]] = []
        expected_dim = self._config.dimension
        batch_size = self._config.batch_size

        for start in range(0, len(items), batch_size):
            batch = items[start : start + batch_size]
            batch_vectors = self._request_batch(endpoint, headers, batch)
            for vec in batch_vectors:
                if expected_dim is None:
                    expected_dim = len(vec)
                elif len(vec) != expected_dim:
                    raise EmbeddingError(
                        f"embedding dimension mismatch for model {self._config.model!r}: "
                        f"expected {expected_dim}, got {len(vec)}"
                    )
            vectors.extend(batch_vectors)
        return vectors

    def _request_batch(
        self,
        endpoint: str,
        headers: dict[str, str],
        batch: list[str],
    ) -> list[list[float]]:
        payload = {"model": self._config.model, "input": batch}
        try:
            response = self._client.post(endpoint, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"embedding request failed ({type(exc).__name__})") from exc

        if response.status_code >= 400:
            raise EmbeddingError(f"embedding endpoint returned HTTP {response.status_code}")

        try:
            body = response.json()
        except ValueError as exc:
            raise EmbeddingError("embedding endpoint returned invalid JSON") from exc

        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list) or len(data) != len(batch):
            got = len(data) if isinstance(data, list) else type(data).__name__
            raise EmbeddingError(f"expected {len(batch)} embeddings, got {got}")

        indexed: list[tuple[int, list[float]]] = []
        for pos, item in enumerate(data):
            if not isinstance(item, dict):
                raise EmbeddingError("malformed embedding item in response")
            raw_vec = item.get("embedding")
            if not isinstance(raw_vec, list) or not raw_vec:
                raise EmbeddingError("embedding item is missing a non-empty vector")
            try:
                vec = [float(v) for v in raw_vec]
            except (TypeError, ValueError) as exc:
                raise EmbeddingError("embedding vector contains non-numeric values") from exc
            if not all(math.isfinite(v) for v in vec):
                raise EmbeddingError("embedding vector contains NaN or infinite values")
            idx = item.get("index", pos)
            if not isinstance(idx, int):
                raise EmbeddingError("embedding item index must be an integer")
            indexed.append((idx, vec))

        indexed.sort(key=lambda pair: pair[0])
        return [vec for _, vec in indexed]
