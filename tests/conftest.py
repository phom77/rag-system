from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

import pytest

from rag import ids
from rag.chunking import ChunkConfig, Passage
from rag.embeddings import embedding_field_name
from rag.opensearch_store import ChunkRecord, OpenSearchStoreError

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_CORPUS = FIXTURES / "sample_corpus"


class FakeEmbedder:
    """Deterministic in-memory embedder for unit tests."""

    def __init__(self, model: str = "fake-embed:v1", dimension: int = 4) -> None:
        self.model = model
        self.dimension = dimension
        self.calls: list[list[str]] = []

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        batch = list(texts)
        self.calls.append(batch)
        vectors: list[list[float]] = []
        for text in batch:
            base = float((sum(ord(c) for c in text) % 97) + 1)
            vectors.append([base / (i + 1) for i in range(self.dimension)])
        return vectors


class FakeChunkStore:
    """In-memory ChunkStore double preserving OpenSearch current/history semantics."""

    def __init__(self) -> None:
        self.index_created = False
        self.vector_fields: dict[str, int] = {}
        self.chunks: dict[str, dict[str, object]] = {}

    def ensure_index(
        self,
        *,
        embedding_model: str | None = None,
        dimension: int | None = None,
    ) -> None:
        self.index_created = True
        if embedding_model is not None and dimension is not None:
            field = embedding_field_name(embedding_model)
            if field in self.vector_fields and self.vector_fields[field] != dimension:
                raise OpenSearchStoreError(
                    f"vector dimension mismatch for {field!r}: index has {self.vector_fields[field]}, got {dimension}"
                )
            self.vector_fields[field] = dimension

    def upsert_revision_chunks(
        self,
        *,
        corpus: str,
        document: str,
        source_path: str,
        revision: str,
        config: ChunkConfig,
        passages: Sequence[Passage],
        embedding_model: str | None = None,
        embeddings: Sequence[Sequence[float]] | None = None,
        was_current_revision: bool = False,
    ) -> None:
        for idx, passage in enumerate(passages):
            cid = ids.chunk_id(document, revision, config.config_id, passage.ordinal)
            record: dict[str, object] = {
                "chunk_id": cid,
                "corpus_id": corpus,
                "doc_id": document,
                "source_path": source_path,
                "revision_id": revision,
                "config_id": config.config_id,
                "ordinal": passage.ordinal,
                "text": passage.text,
                "start_char": passage.start_char,
                "end_char": passage.end_char,
                "start_line": passage.start_line,
                "end_line": passage.end_line,
                "heading_path": tuple(passage.heading_path),
                "is_current": True,
                "embedding_model": embedding_model,
                "embedding_dim": len(embeddings[idx]) if embeddings is not None else None,
                "start_page": passage.start_page,
                "end_page": passage.end_page,
                "parser": passage.parser,
            }
            if embeddings is not None and embedding_model is not None:
                record[embedding_field_name(embedding_model)] = list(embeddings[idx])
            self.chunks[cid] = record

        for _cid, rec in self.chunks.items():
            if (
                rec["doc_id"] == document
                and rec["is_current"]
                and not (rec["revision_id"] == revision and rec["config_id"] == config.config_id)
            ):
                rec["is_current"] = False

    def mark_removed(self, documents: Sequence[str]) -> None:
        doc_set = set(documents)
        for rec in self.chunks.values():
            if rec["doc_id"] in doc_set and rec["is_current"]:
                rec["is_current"] = False

    def count_current_passages(self, corpus: str) -> int:
        return sum(1 for rec in self.chunks.values() if rec["corpus_id"] == corpus and rec["is_current"])

    def current_passages(self, document: str) -> list[ChunkRecord]:
        matched = [rec for rec in self.chunks.values() if rec["doc_id"] == document and rec["is_current"]]
        matched.sort(key=lambda r: int(r["ordinal"]))  # type: ignore[arg-type]
        return [
            ChunkRecord(
                chunk_id=str(r["chunk_id"]),
                corpus_id=str(r["corpus_id"]),
                doc_id=str(r["doc_id"]),
                source_path=str(r["source_path"]),
                revision_id=str(r["revision_id"]),
                config_id=str(r["config_id"]),
                ordinal=int(r["ordinal"]),  # type: ignore[arg-type]
                text=str(r["text"]),
                start_char=int(r["start_char"]),  # type: ignore[arg-type]
                end_char=int(r["end_char"]),  # type: ignore[arg-type]
                start_line=int(r["start_line"]),  # type: ignore[arg-type]
                end_line=int(r["end_line"]),  # type: ignore[arg-type]
                heading_path=tuple(r["heading_path"]),  # type: ignore[arg-type]
                is_current=bool(r["is_current"]),
                embedding_model=r["embedding_model"],  # type: ignore[arg-type]
                embedding_dim=r["embedding_dim"],  # type: ignore[arg-type]
                start_page=r.get("start_page"),  # type: ignore[arg-type]
                end_page=r.get("end_page"),  # type: ignore[arg-type]
                parser=r.get("parser"),  # type: ignore[arg-type]
            )
            for r in matched
        ]

    def validate_vector_field(self, embedding_model: str, dimension: int) -> None:
        if not self.index_created:
            raise OpenSearchStoreError("OpenSearch index 'rag_chunks' does not exist")
        field = embedding_field_name(embedding_model)
        if field not in self.vector_fields:
            raise OpenSearchStoreError(f"vector field {field!r} is not mapped")
        if self.vector_fields[field] != dimension:
            raise OpenSearchStoreError(
                f"vector dimension mismatch for {field!r}: index has {self.vector_fields[field]}, got {dimension}"
            )

    def knn_search(
        self,
        query_vector: Sequence[float],
        *,
        embedding_model: str,
        corpus: str | None = None,
        k: int = 5,
    ) -> list[dict[str, object]]:
        if not self.index_created:
            return []
        field = embedding_field_name(embedding_model)
        q_vec = [float(v) for v in query_vector]
        q_norm = math.sqrt(sum(v * v for v in q_vec))
        scored: list[tuple[float, dict[str, object]]] = []
        for rec in self.chunks.values():
            if not rec.get("is_current"):
                continue
            if corpus is not None and rec.get("corpus_id") != corpus:
                continue
            doc_vec = rec.get(field)
            if not isinstance(doc_vec, list):
                continue
            d_norm = math.sqrt(sum(float(v) * float(v) for v in doc_vec))
            if q_norm == 0 or d_norm == 0:
                cos_sim = 0.0
            else:
                cos_sim = sum(a * float(b) for a, b in zip(q_vec, doc_vec, strict=True)) / (q_norm * d_norm)
            score = (1.0 + cos_sim) / 2.0
            payload = {key: val for key, val in rec.items() if not str(key).startswith("chunk_embedding")}
            payload["score"] = score
            scored.append((score, payload))
        scored.sort(key=lambda item: (-item[0], str(item[1].get("chunk_id", ""))))
        return [item[1] for item in scored[:k]]


@pytest.fixture
def write(tmp_path: Path):
    """Write a file under ``tmp_path / 'corpus'`` and return its path."""
    root = tmp_path / "corpus"
    root.mkdir()

    def _write(relative: str, content: str | bytes) -> Path:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8", newline="")
        return path

    _write.root = root
    return _write


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "db" / "rag.sqlite3"


@pytest.fixture
def fake_store() -> FakeChunkStore:
    return FakeChunkStore()


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()
