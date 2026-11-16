from __future__ import annotations

import math
import os
import shutil
import uuid

import pytest

from rag import storage
from rag.chunking import ChunkConfig
from rag.config import OpenSearchConfig, load_env
from rag.embeddings import embedding_field_name
from rag.ingest import ingest_directory
from rag.opensearch_store import OpenSearchChunkStore, OpenSearchStoreError, create_client
from rag.retrieval import retrieve_chunks

from conftest import SAMPLE_CORPUS, FakeEmbedder

pytestmark = pytest.mark.skipif(
    os.getenv("RAG_RUN_OPENSEARCH_IT") != "1",
    reason="Set RAG_RUN_OPENSEARCH_IT=1 to run live Docker OpenSearch integration tests.",
)


def _unit_vector(dim: int, hot_index: int) -> list[float]:
    vec = [0.001] * dim
    vec[hot_index] = 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def test_live_opensearch_https_2560_dim_lifecycle_and_knn_search(tmp_path, db_path):
    load_env()
    os_config = OpenSearchConfig.from_env(index_name=f"rag_it_{uuid.uuid4().hex[:10]}")
    client = create_client(os_config)
    store = OpenSearchChunkStore(client, index_name=os_config.index_name)
    store.ping()

    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=2560)
    cfg = ChunkConfig(chunk_size=450, chunk_overlap=50)

    try:
        first = ingest_directory(corpus, db_path, chunk_store=store, embedder=embedder, config=cfg)
        assert first.exit_code == 0
        assert first.counts["new"] == 3
        assert first.total_passages >= 3

        mapping = client.indices.get_mapping(index=os_config.index_name)
        props = mapping[os_config.index_name]["mappings"]["properties"]
        vec_field = embedding_field_name("qwen3-embedding:4b-q8_0")
        assert props[vec_field]["type"] == "knn_vector"
        assert props[vec_field]["dimension"] == 2560
        assert props[vec_field]["method"]["engine"] == "faiss"
        assert props[vec_field]["method"]["space_type"] == "cosinesimil"

        # Verify dimension mismatch guard against live OpenSearch mapping.
        with pytest.raises(OpenSearchStoreError, match="dimension mismatch"):
            store.ensure_index(embedding_model="qwen3-embedding:4b-q8_0", dimension=1536)

        # Idempotent rerun should leave total passages unchanged.
        second = ingest_directory(corpus, db_path, chunk_store=store, embedder=embedder, config=cfg)
        assert second.counts["unchanged"] == 3
        assert second.total_passages == first.total_passages

        # Edit one file, delete the other, and rerun.
        (corpus / "huong-dan-van-hanh.md").write_text("# Updated\n\nNội dung mới hoàn toàn.\n", encoding="utf-8")
        (corpus / "guides" / "release-notes.markdown").unlink()
        third = ingest_directory(corpus, db_path, chunk_store=store, embedder=embedder, config=cfg)
        assert third.counts["updated"] == 1
        assert third.counts["unchanged"] == 1
        assert third.counts["removed"] == 1
        assert third.total_passages == 2

        conn = storage.connect(db_path)
        try:
            docs = storage.find_documents(conn, "huong-dan-van-hanh.md")
            assert len(docs) == 1
            passages = store.current_passages(docs[0]["doc_id"])
            assert len(passages) == 1
            assert "Nội dung mới hoàn toàn." in passages[0].text
        finally:
            conn.close()

        # Verify real faiss cosinesimil kNN query works end-to-end.
        query_vec = _unit_vector(2560, 0)
        hits = store.knn_search(query_vec, embedding_model="qwen3-embedding:4b-q8_0", k=3)
        assert len(hits) == 2
        assert any("Nội dung mới hoàn toàn." in h["text"] for h in hits)

        # Verify scoped retrieve_chunks pipeline against live OpenSearch + SQLite.
        retrieved = retrieve_chunks("Nội dung mới", db_path, chunk_store=store, embedder=embedder, k=3)
        assert len(retrieved.hits) == 2
        assert any(h.source_path == "huong-dan-van-hanh.md" and h.start_line == 1 for h in retrieved.hits)
    finally:
        if client.indices.exists(index=os_config.index_name):
            client.indices.delete(index=os_config.index_name)
