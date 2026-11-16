from __future__ import annotations

import json

import httpx
import pytest

from rag import storage
from rag.config import EmbeddingConfig
from rag.docling_client import DoclingConversionResult, ExtractedPage
from rag.embeddings import EmbeddingError, OpenAICompatibleEmbedder
from rag.ingest import ingest_directory
from rag.opensearch_store import OpenSearchStoreError
from rag.retrieval import QueryValidationError, RetrievalError, retrieve_chunks

from conftest import FakeEmbedder


class _KeywordEmbedder:
    """Embedder projecting specific keywords onto orthogonal axes for deterministic ranking."""

    def __init__(self, model: str = "fake-embed:v1", dimension: int = 3) -> None:
        self.model = model
        self.dimension = dimension
        self.calls: list[list[str]] = []

    def embed_texts(self, texts):
        batch = list(texts)
        self.calls.append(batch)
        vectors = []
        for text in batch:
            lower = text.lower()
            v0 = 1.0 if ("onboarding" in lower or "thử việc" in lower) else 0.05
            v1 = 1.0 if ("bảo mật" in lower or "mật khẩu" in lower) else 0.05
            v2 = 1.0 if ("nghỉ phép" in lower or "làm việc" in lower) else 0.05
            vectors.append([v0, v1, v2])
        return vectors


def test_retrieve_chunks_ranks_relevant_passages_and_isolates_corpus(tmp_path, db_path, fake_store):
    corpus_a = tmp_path / "corpus_a"
    corpus_b = tmp_path / "corpus_b"
    corpus_a.mkdir()
    corpus_b.mkdir()
    (corpus_a / "hr.md").write_text("# Thời gian làm việc\n\nNghỉ phép năm 12 ngày.\n", encoding="utf-8")
    (corpus_a / "sec.md").write_text("# Bảo mật\n\nQuy định mật khẩu 12 ký tự.\n", encoding="utf-8")
    # Stronger exact match in corpus_b must be excluded when querying corpus_a.
    (corpus_b / "secret.md").write_text("# Bảo mật tuyệt đối\n\nMật khẩu mật khẩu mật khẩu.\n", encoding="utf-8")

    embedder = _KeywordEmbedder()
    ingest_directory(corpus_a, db_path, chunk_store=fake_store, embedder=embedder)
    ingest_directory(corpus_b, db_path, chunk_store=fake_store, embedder=embedder)

    result = retrieve_chunks(
        "quy định mật khẩu",
        db_path,
        chunk_store=fake_store,
        embedder=embedder,
        root_path=corpus_a,
        k=2,
    )

    assert result.corpus.root_path == str(corpus_a.resolve())
    assert len(result.hits) == 2
    assert result.hits[0].source_path == "sec.md"
    assert result.hits[0].heading_path == ("Bảo mật",)
    assert result.hits[0].start_line == 1
    assert all(hit.corpus_id == result.corpus.corpus_id for hit in result.hits)


def test_retrieve_chunks_excludes_retired_and_removed_revisions(write, db_path, fake_store):
    write("policy.md", "# Bảo mật\n\nMật khẩu cũ 6 ký tự.\n")
    embedder = _KeywordEmbedder()
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=embedder)

    write("policy.md", "# Thời gian làm việc\n\nGiờ làm việc 08:30.\n")
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=embedder)

    res = retrieve_chunks("mật khẩu cũ", db_path, chunk_store=fake_store, embedder=embedder, k=5)
    assert len(res.hits) == 1
    assert "08:30" in res.hits[0].text

    (write.root / "policy.md").unlink()
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=embedder)
    empty_res = retrieve_chunks("mật khẩu", db_path, chunk_store=fake_store, embedder=embedder, k=5)
    assert empty_res.hits == ()


def test_retrieve_chunks_rejects_empty_query_and_missing_db(tmp_path, db_path, fake_store, fake_embedder):
    with pytest.raises(QueryValidationError, match="empty"):
        retrieve_chunks("   \n ", db_path, chunk_store=fake_store, embedder=fake_embedder)

    with pytest.raises(storage.CorpusResolutionError, match="database not found"):
        retrieve_chunks("hello", tmp_path / "missing.sqlite3", chunk_store=fake_store, embedder=fake_embedder)
    assert not (tmp_path / "missing.sqlite3").exists()


def test_retrieve_chunks_rejects_unembedded_and_model_or_dim_mismatch(write, db_path, fake_store):
    write("doc.md", "# Title\n\nBody.\n")
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=None)

    with pytest.raises(RetrievalError, match="no embeddings"):
        retrieve_chunks("title", db_path, chunk_store=fake_store, embedder=FakeEmbedder())

    ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=FakeEmbedder(model="model-a", dimension=4),
    )

    with pytest.raises(RetrievalError, match="embedding model mismatch"):
        retrieve_chunks(
            "title",
            db_path,
            chunk_store=fake_store,
            embedder=FakeEmbedder(model="model-b", dimension=4),
        )

    with pytest.raises(OpenSearchStoreError, match="dimension mismatch"):
        retrieve_chunks(
            "title",
            db_path,
            chunk_store=fake_store,
            embedder=FakeEmbedder(model="model-a", dimension=8),
        )


def test_retrieve_chunks_propagates_embedder_http_failure(write, db_path, fake_store, fake_embedder):
    write("doc.md", "# Title\n\nBody.\n")
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    cfg = EmbeddingConfig(
        base_url="https://example.ngrok.app/v1",
        api_key="sk-secret",
        model=fake_embedder.model,
        dimension=fake_embedder.dimension,
    )
    bad_embedder = OpenAICompatibleEmbedder(
        cfg,
        client=httpx.Client(transport=httpx.MockTransport(fail_handler)),
    )
    with pytest.raises(EmbeddingError, match="HTTP 503"):
        retrieve_chunks("title", db_path, chunk_store=fake_store, embedder=bad_embedder)


def test_retrieve_chunks_preserves_page_and_parser_lineage(write, db_path, fake_store, fake_embedder):
    write("manual.pdf", b"%PDF-1.4\n...")

    class _DoclingStub:
        parser_key = "docling:ocr=0,lang=-,table=1"

        def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
            return DoclingConversionResult(
                pages=(ExtractedPage(page_no=3, text="# Manual\n\nQuy trình onboarding."),),
                full_text="# Manual\n\nQuy trình onboarding.",
                parser_key=self.parser_key,
            )

    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder, docling_client=_DoclingStub())
    res = retrieve_chunks("onboarding", db_path, chunk_store=fake_store, embedder=fake_embedder, k=2)

    assert len(res.hits) == 1
    assert res.hits[0].start_page == 3
    assert res.hits[0].end_page == 3
    assert res.hits[0].parser == "docling:ocr=0,lang=-,table=1"
