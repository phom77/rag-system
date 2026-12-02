"""Scoped vector retrieval over current OpenSearch chunks."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

from rag import storage
from rag.embeddings import Embedder
from rag.opensearch_store import ChunkStore

DEFAULT_TOP_K = 5


class QueryValidationError(Exception):
    """Raised when a search query or retrieval parameter is invalid."""


class RetrievalError(Exception):
    """Raised when retrieval fails due to model/index incompatibility."""


@dataclass(frozen=True)
class RetrievalHit:
    """A single ranked passage returned from OpenSearch with full lineage."""

    chunk_id: str
    corpus_id: str
    doc_id: str
    source_path: str
    revision_id: str
    config_id: str
    ordinal: int
    text: str
    start_char: int
    end_char: int
    start_line: int
    end_line: int
    heading_path: tuple[str, ...]
    score: float
    start_page: int | None = None
    end_page: int | None = None
    parser: str | None = None


@dataclass(frozen=True)
class RetrievalResult:
    """Scoped retrieval outcome for a single query."""

    corpus: storage.CorpusRecord
    query: str
    embedding_model: str
    hits: tuple[RetrievalHit, ...]


def normalize_query(query: str) -> str:
    """Validate and NFC-normalize a user search query."""
    cleaned = unicodedata.normalize("NFC", query).strip()
    if not cleaned:
        raise QueryValidationError("query must not be empty")
    return cleaned


def retrieve_chunks(
    query: str,
    db_path: Path,
    *,
    chunk_store: ChunkStore,
    embedder: Embedder,
    root_path: Path | str | None = None,
    k: int = DEFAULT_TOP_K,
    min_score: float | None = None,
) -> RetrievalResult:
    """Resolve corpus scope, embed ``query``, and run kNN search over current chunks."""
    normalized_query = normalize_query(query)
    if k < 1:
        raise QueryValidationError(f"k must be >= 1, got {k}")
    if min_score is not None and min_score < 0.0:
        raise QueryValidationError(f"min_score must be >= 0.0, got {min_score}")
    if not db_path.is_file():
        raise storage.CorpusResolutionError(f"database not found: {db_path}")

    conn = storage.connect(db_path)
    try:
        corpus = storage.resolve_corpus(conn, root_path)
        models = storage.corpus_embedding_models(conn, corpus.corpus_id)
    finally:
        conn.close()

    if not models:
        return RetrievalResult(
            corpus=corpus,
            query=normalized_query,
            embedding_model=embedder.model,
            hits=(),
        )

    embedded_models = [m for m in models if m is not None]
    if not embedded_models:
        raise RetrievalError(
            "active documents in corpus have no embeddings; re-run 'rag ingest' without --no-embed"
        )
    if embedder.model not in embedded_models:
        raise RetrievalError(
            f"embedding model mismatch: corpus indexed with {embedded_models}, "
            f"query configured with {embedder.model!r}"
        )

    if embedder.dimension is not None:
        chunk_store.validate_vector_field(embedder.model, embedder.dimension)

    vectors = embedder.embed_texts([normalized_query])
    if len(vectors) != 1:
        raise RetrievalError(f"expected 1 query embedding vector, got {len(vectors)}")
    query_vector = vectors[0]

    if embedder.dimension is None:
        chunk_store.validate_vector_field(embedder.model, len(query_vector))

    raw_hits = chunk_store.knn_search(
        query_vector,
        embedding_model=embedder.model,
        corpus=corpus.corpus_id,
        k=k,
    )

    hits: list[RetrievalHit] = []
    for item in raw_hits:
        score = float(item.get("score") or 0.0)
        if min_score is not None and score < min_score:
            continue
        hits.append(
            RetrievalHit(
                chunk_id=str(item["chunk_id"]),
                corpus_id=str(item["corpus_id"]),
                doc_id=str(item["doc_id"]),
                source_path=str(item["source_path"]),
                revision_id=str(item["revision_id"]),
                config_id=str(item["config_id"]),
                ordinal=int(item["ordinal"]),
                text=str(item["text"]),
                start_char=int(item["start_char"]),
                end_char=int(item["end_char"]),
                start_line=int(item["start_line"]),
                end_line=int(item["end_line"]),
                heading_path=tuple(item.get("heading_path") or ()),
                score=score,
                start_page=item.get("start_page"),
                end_page=item.get("end_page"),
                parser=item.get("parser"),
            )
        )

    return RetrievalResult(
        corpus=corpus,
        query=normalized_query,
        embedding_model=embedder.model,
        hits=tuple(hits),
    )
