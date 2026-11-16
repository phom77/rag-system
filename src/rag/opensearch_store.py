"""OpenSearch persistence for document chunks and dense vector embeddings."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from opensearchpy import OpenSearch

from rag import ids
from rag.chunking import ChunkConfig, Passage
from rag.config import OpenSearchConfig
from rag.embeddings import embedding_field_name

DEFAULT_KNN_EF_CONSTRUCTION = 100
DEFAULT_KNN_M = 16
DEFAULT_BULK_BATCH_SIZE = 100


class OpenSearchStoreError(Exception):
    """Raised when OpenSearch setup, schema compatibility, or writes fail."""


@dataclass(frozen=True)
class ChunkRecord:
    """Stored chunk returned from OpenSearch."""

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
    is_current: bool
    embedding_model: str | None = None
    embedding_dim: int | None = None
    start_page: int | None = None
    end_page: int | None = None
    parser: str | None = None


class ChunkStore(Protocol):
    """Persistence contract for chunk storage and vector readiness."""

    def ensure_index(
        self,
        *,
        embedding_model: str | None = None,
        dimension: int | None = None,
    ) -> None: ...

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
    ) -> None: ...

    def mark_removed(self, documents: Sequence[str]) -> None: ...

    def count_current_passages(self, corpus: str) -> int: ...

    def current_passages(self, document: str) -> list[ChunkRecord]: ...

    def validate_vector_field(self, embedding_model: str, dimension: int) -> None: ...

    def knn_search(
        self,
        query_vector: Sequence[float],
        *,
        embedding_model: str,
        corpus: str | None = None,
        k: int = 5,
    ) -> list[dict[str, Any]]: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_knn_vector_field(
    dimension: int,
    *,
    ef_construction: int = DEFAULT_KNN_EF_CONSTRUCTION,
    m: int = DEFAULT_KNN_M,
) -> dict[str, Any]:
    """Build a ``faiss`` HNSW ``knn_vector`` mapping using cosine similarity."""
    if dimension <= 0:
        raise ValueError("dimension must be positive")
    return {
        "type": "knn_vector",
        "dimension": dimension,
        "method": {
            "name": "hnsw",
            "engine": "faiss",
            "space_type": "cosinesimil",
            "parameters": {
                "ef_construction": ef_construction,
                "m": m,
            },
        },
    }


def build_base_mappings() -> dict[str, Any]:
    """Return the static field mappings for chunk lineage and text."""
    return {
        "properties": {
            "chunk_id": {"type": "keyword"},
            "corpus_id": {"type": "keyword"},
            "doc_id": {"type": "keyword"},
            "source_path": {"type": "keyword"},
            "revision_id": {"type": "keyword"},
            "config_id": {"type": "keyword"},
            "ordinal": {"type": "integer"},
            "text": {"type": "text"},
            "start_char": {"type": "integer"},
            "end_char": {"type": "integer"},
            "start_line": {"type": "integer"},
            "end_line": {"type": "integer"},
            "start_page": {"type": "integer"},
            "end_page": {"type": "integer"},
            "parser": {"type": "keyword"},
            "heading_path": {"type": "keyword"},
            "is_current": {"type": "boolean"},
            "embedding_model": {"type": "keyword"},
            "embedding_dim": {"type": "integer"},
            "indexed_at": {"type": "date"},
        }
    }


def create_client(config: OpenSearchConfig) -> OpenSearch:
    """Create a configured ``opensearch-py`` client."""
    use_ssl = config.url.startswith("https://")
    http_auth = (config.username, config.password) if config.password else None
    return OpenSearch(
        hosts=[config.url],
        http_auth=http_auth,
        use_ssl=use_ssl,
        verify_certs=config.verify_ssl,
        ssl_assert_hostname=config.verify_ssl,
        ssl_show_warn=False,
        ca_certs=config.ca_certs,
        timeout=config.timeout,
    )


class OpenSearchChunkStore:
    """Stores chunk documents and per-model ``knn_vector`` embeddings in OpenSearch."""

    def __init__(
        self,
        client: Any,
        *,
        index_name: str = "rag_chunks",
        number_of_shards: int = 1,
        number_of_replicas: int = 0,
        ef_construction: int = DEFAULT_KNN_EF_CONSTRUCTION,
        m: int = DEFAULT_KNN_M,
    ) -> None:
        self._client = client
        self.index_name = index_name
        self._number_of_shards = number_of_shards
        self._number_of_replicas = number_of_replicas
        self._ef_construction = ef_construction
        self._m = m

    def ping(self) -> None:
        """Verify OpenSearch is reachable and credentials are accepted."""
        try:
            ok = self._client.ping()
        except Exception as exc:
            raise OpenSearchStoreError(f"OpenSearch connection failed: {type(exc).__name__}: {exc}") from exc
        if not ok:
            raise OpenSearchStoreError("OpenSearch ping returned false; check URL and credentials")

    def ensure_index(
        self,
        *,
        embedding_model: str | None = None,
        dimension: int | None = None,
    ) -> None:
        """Create the chunk index if absent and validate/add the model vector field."""
        if (embedding_model is None) != (dimension is None):
            raise ValueError("embedding_model and dimension must be provided together")

        field_name = embedding_field_name(embedding_model) if embedding_model else None

        try:
            exists = bool(self._client.indices.exists(index=self.index_name))
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to check OpenSearch index {self.index_name!r}: {exc}") from exc

        if not exists:
            mappings = build_base_mappings()
            if field_name is not None and dimension is not None:
                mappings["properties"][field_name] = build_knn_vector_field(
                    dimension,
                    ef_construction=self._ef_construction,
                    m=self._m,
                )
            body = {
                "settings": {
                    "index": {
                        "knn": True,
                        "number_of_shards": self._number_of_shards,
                        "number_of_replicas": self._number_of_replicas,
                    }
                },
                "mappings": mappings,
            }
            try:
                self._client.indices.create(index=self.index_name, body=body)
            except Exception as exc:
                # Re-check in case of concurrent creation before failing.
                if not self._client.indices.exists(index=self.index_name):
                    raise OpenSearchStoreError(f"failed to create OpenSearch index {self.index_name!r}: {exc}") from exc
            if field_name is None:
                return

        if field_name is None or dimension is None:
            return

        existing_props = self._get_index_properties()
        if field_name in existing_props:
            self._validate_vector_field(field_name, existing_props[field_name], dimension)
            return

        try:
            self._client.indices.put_mapping(
                index=self.index_name,
                body={
                    "properties": {
                        field_name: build_knn_vector_field(
                            dimension,
                            ef_construction=self._ef_construction,
                            m=self._m,
                        )
                    }
                },
            )
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to map vector field {field_name!r}: {exc}") from exc

        updated_props = self._get_index_properties()
        if field_name not in updated_props:
            raise OpenSearchStoreError(f"vector field {field_name!r} missing after put_mapping")
        self._validate_vector_field(field_name, updated_props[field_name], dimension)

    def _get_index_properties(self) -> dict[str, Any]:
        try:
            raw = self._client.indices.get_mapping(index=self.index_name)
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to read mapping for {self.index_name!r}: {exc}") from exc
        if self.index_name in raw:
            return raw[self.index_name].get("mappings", {}).get("properties", {})
        if len(raw) == 1:
            only_entry = next(iter(raw.values()))
            return only_entry.get("mappings", {}).get("properties", {})
        return {}

    @staticmethod
    def _validate_vector_field(field_name: str, definition: dict[str, Any], expected_dim: int) -> None:
        if definition.get("type") != "knn_vector":
            raise OpenSearchStoreError(
                f"field {field_name!r} has incompatible type {definition.get('type')!r} (expected 'knn_vector')"
            )
        actual_dim = definition.get("dimension")
        if actual_dim != expected_dim:
            raise OpenSearchStoreError(
                f"vector dimension mismatch for {field_name!r}: index has {actual_dim}, got {expected_dim}"
            )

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
        """Index all chunks of a revision and mark older revisions of ``document`` non-current."""
        if embeddings is not None:
            if embedding_model is None:
                raise ValueError("embedding_model is required when embeddings are provided")
            if len(embeddings) != len(passages):
                raise ValueError("embeddings length must match passages length")

        vector_field = embedding_field_name(embedding_model) if embedding_model else None
        now = utc_now()
        ops: list[dict[str, Any]] = []
        for idx, passage in enumerate(passages):
            cid = ids.chunk_id(document, revision, config.config_id, passage.ordinal)
            doc_body: dict[str, Any] = {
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
                "heading_path": list(passage.heading_path),
                "is_current": True,
                "indexed_at": now,
            }
            if passage.start_page is not None:
                doc_body["start_page"] = passage.start_page
            if passage.end_page is not None:
                doc_body["end_page"] = passage.end_page
            if passage.parser is not None:
                doc_body["parser"] = passage.parser
            if embeddings is not None and vector_field is not None:
                vec = [float(v) for v in embeddings[idx]]
                doc_body["embedding_model"] = embedding_model
                doc_body["embedding_dim"] = len(vec)
                doc_body[vector_field] = vec

            ops.append({"index": {"_index": self.index_name, "_id": cid}})
            ops.append(doc_body)

        for start in range(0, len(ops), DEFAULT_BULK_BATCH_SIZE * 2):
            batch_ops = ops[start : start + DEFAULT_BULK_BATCH_SIZE * 2]
            is_last_batch = start + DEFAULT_BULK_BATCH_SIZE * 2 >= len(ops)
            try:
                resp = self._client.bulk(
                    index=self.index_name,
                    body=batch_ops,
                    refresh="wait_for" if is_last_batch else False,
                )
            except Exception as exc:
                self._cleanup_failed_revision(document, revision, config.config_id, was_current_revision)
                raise OpenSearchStoreError(f"OpenSearch bulk index failed: {exc}") from exc

            if isinstance(resp, dict) and resp.get("errors"):
                self._cleanup_failed_revision(document, revision, config.config_id, was_current_revision)
                raise OpenSearchStoreError("OpenSearch bulk index reported item errors")

        self._mark_older_revisions_not_current(document, revision, config.config_id)

    def _cleanup_failed_revision(
        self,
        document: str,
        revision: str,
        config_id: str,
        was_current_revision: bool,
    ) -> None:
        if was_current_revision:
            return
        try:
            self._client.delete_by_query(
                index=self.index_name,
                body={
                    "query": {
                        "bool": {
                            "filter": [
                                {"term": {"doc_id": document}},
                                {"term": {"revision_id": revision}},
                                {"term": {"config_id": config_id}},
                            ]
                        }
                    }
                },
                refresh=True,
                conflicts="proceed",
            )
        except Exception:
            # Best-effort cleanup; primary OpenSearchStoreError will still be raised.
            pass

    def _mark_older_revisions_not_current(self, document: str, revision: str, config_id: str) -> None:
        try:
            self._client.update_by_query(
                index=self.index_name,
                body={
                    "script": {"source": "ctx._source.is_current = false", "lang": "painless"},
                    "query": {
                        "bool": {
                            "filter": [
                                {"term": {"doc_id": document}},
                                {"term": {"is_current": True}},
                            ],
                            "must_not": [
                                {
                                    "bool": {
                                        "filter": [
                                            {"term": {"revision_id": revision}},
                                            {"term": {"config_id": config_id}},
                                        ]
                                    }
                                }
                            ],
                        }
                    },
                },
                refresh=True,
                conflicts="proceed",
            )
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to retire old chunks for {document}: {exc}") from exc

    def mark_removed(self, documents: Sequence[str]) -> None:
        """Mark all current chunks belonging to ``documents`` as non-current."""
        doc_list = list(documents)
        if not doc_list:
            return
        if not self._client.indices.exists(index=self.index_name):
            return
        try:
            self._client.update_by_query(
                index=self.index_name,
                body={
                    "script": {"source": "ctx._source.is_current = false", "lang": "painless"},
                    "query": {
                        "bool": {
                            "filter": [
                                {"terms": {"doc_id": doc_list}},
                                {"term": {"is_current": True}},
                            ]
                        }
                    },
                },
                refresh=True,
                conflicts="proceed",
            )
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to mark removed chunks non-current: {exc}") from exc

    def count_current_passages(self, corpus: str) -> int:
        if not self._client.indices.exists(index=self.index_name):
            return 0
        resp = self._client.count(
            index=self.index_name,
            body={
                "query": {
                    "bool": {
                        "filter": [
                            {"term": {"corpus_id": corpus}},
                            {"term": {"is_current": True}},
                        ]
                    }
                }
            },
        )
        return int(resp["count"])

    def current_passages(self, document: str) -> list[ChunkRecord]:
        if not self._client.indices.exists(index=self.index_name):
            return []
        resp = self._client.search(
            index=self.index_name,
            body={
                "query": {
                    "bool": {
                        "filter": [
                            {"term": {"doc_id": document}},
                            {"term": {"is_current": True}},
                        ]
                    }
                },
                "sort": [{"ordinal": {"order": "asc"}}],
                "size": 10000,
                "_source": {"excludes": ["chunk_embedding*"]},
            },
        )
        hits = resp.get("hits", {}).get("hits", [])
        records: list[ChunkRecord] = []
        for hit in hits:
            src = hit["_source"]
            records.append(
                ChunkRecord(
                    chunk_id=src["chunk_id"],
                    corpus_id=src["corpus_id"],
                    doc_id=src["doc_id"],
                    source_path=src["source_path"],
                    revision_id=src["revision_id"],
                    config_id=src["config_id"],
                    ordinal=int(src["ordinal"]),
                    text=src["text"],
                    start_char=int(src["start_char"]),
                    end_char=int(src["end_char"]),
                    start_line=int(src["start_line"]),
                    end_line=int(src["end_line"]),
                    heading_path=tuple(src.get("heading_path", ())),
                    is_current=bool(src["is_current"]),
                    embedding_model=src.get("embedding_model"),
                    embedding_dim=src.get("embedding_dim"),
                    start_page=src.get("start_page"),
                    end_page=src.get("end_page"),
                    parser=src.get("parser"),
                )
            )
        return records

    def validate_vector_field(self, embedding_model: str, dimension: int) -> None:
        """Read-only validation that ``embedding_model``'s vector field exists with ``dimension``."""
        field_name = embedding_field_name(embedding_model)
        try:
            exists = bool(self._client.indices.exists(index=self.index_name))
        except Exception as exc:
            raise OpenSearchStoreError(f"failed to check OpenSearch index {self.index_name!r}: {exc}") from exc
        if not exists:
            raise OpenSearchStoreError(f"OpenSearch index {self.index_name!r} does not exist; run 'rag ingest' first")
        props = self._get_index_properties()
        if field_name not in props:
            raise OpenSearchStoreError(
                f"vector field {field_name!r} is not mapped in {self.index_name!r}; run 'rag ingest' with model {embedding_model!r}"
            )
        self._validate_vector_field(field_name, props[field_name], dimension)

    def knn_search(
        self,
        query_vector: Sequence[float],
        *,
        embedding_model: str,
        corpus: str | None = None,
        k: int = 5,
    ) -> list[dict[str, Any]]:
        """Run a kNN similarity query over current chunks for ``embedding_model``."""
        if not self._client.indices.exists(index=self.index_name):
            return []
        vector_field = embedding_field_name(embedding_model)
        filters: list[dict[str, Any]] = [{"term": {"is_current": True}}]
        if corpus is not None:
            filters.append({"term": {"corpus_id": corpus}})
        try:
            resp = self._client.search(
                index=self.index_name,
                body={
                    "size": k,
                    "_source": {"excludes": ["chunk_embedding*"]},
                    "query": {
                        "knn": {
                            vector_field: {
                                "vector": [float(v) for v in query_vector],
                                "k": k,
                                "filter": {"bool": {"filter": filters}},
                            }
                        }
                    },
                },
            )
        except Exception as exc:
            raise OpenSearchStoreError(f"OpenSearch kNN search failed: {exc}") from exc
        return [
            {"score": hit.get("_score"), **hit["_source"]}
            for hit in resp.get("hits", {}).get("hits", [])
        ]
