from __future__ import annotations

import json

import httpx
import pytest

from rag.config import ConfigError, EmbeddingConfig
from rag.embeddings import (
    EmbeddingError,
    OpenAICompatibleEmbedder,
    embedding_field_name,
    normalize_model_name,
)


def test_model_name_normalization_matches_openrag_convention():
    assert normalize_model_name("qwen3-embedding:4b-q8_0") == "qwen3_embedding_4b_q8_0"
    assert embedding_field_name("qwen3-embedding:4b-q8_0") == "chunk_embedding_qwen3_embedding_4b_q8_0"
    assert embedding_field_name("ibm/slate-125m.v1") == "chunk_embedding_ibm_slate_125m_v1"


def test_embedder_batches_requests_and_sorts_by_index():
    seen_requests: list[tuple[dict[str, str], dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((dict(request.headers), json.loads(request.content.decode("utf-8"))))
        inputs = seen_requests[-1][1]["input"]
        # Reverse order in response to verify index-based sorting.
        data = [
            {"index": i, "embedding": [float(i + 1), 0.5, 0.25]}
            for i in reversed(range(len(inputs)))  # type: ignore[arg-type]
        ]
        return httpx.Response(200, json={"data": data})

    cfg = EmbeddingConfig(
        base_url="https://example.ngrok.app/v1/",
        api_key="sk-rag-secret-token-for-testing-1234",
        model="qwen3-embedding:4b-q8_0",
        dimension=3,
        batch_size=2,
    )
    client = httpx.Client(transport=httpx.MockTransport(handler))
    embedder = OpenAICompatibleEmbedder(cfg, client=client)

    vectors = embedder.embed_texts(["a", "b", "c", "d", "e"])

    assert len(seen_requests) == 3
    assert [req[1]["input"] for req in seen_requests] == [["a", "b"], ["c", "d"], ["e"]]
    assert seen_requests[0][0]["authorization"] == "Bearer sk-rag-secret-token-for-testing-1234"
    assert seen_requests[0][0]["ngrok-skip-browser-warning"] == "true"
    assert vectors == [
        [1.0, 0.5, 0.25],
        [2.0, 0.5, 0.25],
        [1.0, 0.5, 0.25],
        [2.0, 0.5, 0.25],
        [1.0, 0.5, 0.25],
    ]


def test_embedder_rejects_dimension_mismatch():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 2.0]}]})

    cfg = EmbeddingConfig(
        base_url="https://example.ngrok.app/v1",
        api_key="sk-rag-secret-token-for-testing-1234",
        model="qwen3-embedding:4b-q8_0",
        dimension=2560,
    )
    embedder = OpenAICompatibleEmbedder(cfg, client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(EmbeddingError, match="expected 2560, got 2"):
        embedder.embed_texts(["hello"])


def test_embedder_http_error_does_not_leak_api_key():
    secret = "sk-rag-very-secret-key-999999999"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    cfg = EmbeddingConfig(
        base_url="https://example.ngrok.app/v1",
        api_key=secret,
        model="qwen3-embedding:4b-q8_0",
        dimension=3,
    )
    embedder = OpenAICompatibleEmbedder(cfg, client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(EmbeddingError, match="HTTP 401") as exc_info:
        embedder.embed_texts(["hello"])
    assert secret not in str(exc_info.value)


def test_embedding_config_validates_bounds():
    with pytest.raises(ConfigError, match="RAG_EMBEDDING_BASE_URL"):
        EmbeddingConfig(base_url="")
    with pytest.raises(ConfigError, match="RAG_EMBEDDING_BATCH_SIZE"):
        EmbeddingConfig(base_url="https://example.com/v1", batch_size=257)
