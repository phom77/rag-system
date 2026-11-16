from __future__ import annotations

from typing import Any

import pytest

from rag.chunking import ChunkConfig, Passage
from rag.opensearch_store import OpenSearchChunkStore, OpenSearchStoreError, build_knn_vector_field


class _FakeIndicesAPI:
    def __init__(self) -> None:
        self.mappings: dict[str, dict[str, Any]] = {}
        self.settings: dict[str, dict[str, Any]] = {}

    def exists(self, *, index: str) -> bool:
        return index in self.mappings

    def create(self, *, index: str, body: dict[str, Any]) -> dict[str, Any]:
        self.settings[index] = body.get("settings", {})
        self.mappings[index] = body.get("mappings", {"properties": {}})
        return {"acknowledged": True}

    def get_mapping(self, *, index: str) -> dict[str, Any]:
        return {index: {"mappings": self.mappings[index]}}

    def put_mapping(self, *, index: str, body: dict[str, Any]) -> dict[str, Any]:
        self.mappings[index]["properties"].update(body.get("properties", {}))
        return {"acknowledged": True}


class _FakeOpenSearchClient:
    def __init__(self) -> None:
        self.indices = _FakeIndicesAPI()
        self.docs: dict[str, dict[str, Any]] = {}
        self.bulk_calls: list[list[dict[str, Any]]] = []
        self.fail_on_bulk_call: int | None = None
        self.delete_by_query_calls = 0
        self.search_bodies: list[dict[str, Any]] = []

    def ping(self) -> bool:
        return True

    def bulk(self, *, index: str, body: list[dict[str, Any]], refresh: str | bool = False) -> dict[str, Any]:
        self.bulk_calls.append(body)
        if self.fail_on_bulk_call == len(self.bulk_calls):
            raise RuntimeError("injected bulk failure")
        for i in range(0, len(body), 2):
            doc_id = body[i]["index"]["_id"]
            self.docs[doc_id] = dict(body[i + 1])
        return {"errors": False}

    def delete_by_query(self, *, index: str, body: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        self.delete_by_query_calls += 1
        filters = body["query"]["bool"]["filter"]
        criteria = {next(iter(f["term"].keys())): next(iter(f["term"].values())) for f in filters}
        to_del = [
            cid for cid, doc in self.docs.items()
            if all(doc.get(k) == v for k, v in criteria.items())
        ]
        for cid in to_del:
            del self.docs[cid]
        return {"deleted": len(to_del)}

    def update_by_query(self, *, index: str, body: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        bool_q = body["query"]["bool"]
        filters = bool_q.get("filter", [])
        must_not = bool_q.get("must_not", [])
        updated = 0
        for doc in self.docs.values():
            if not _matches_filters(doc, filters):
                continue
            if any(_matches_filters(doc, mn["bool"]["filter"]) for mn in must_not):
                continue
            doc["is_current"] = False
            updated += 1
        return {"updated": updated}

    def count(self, *, index: str, body: dict[str, Any]) -> dict[str, int]:
        filters = body["query"]["bool"]["filter"]
        return {"count": sum(1 for doc in self.docs.values() if _matches_filters(doc, filters))}

    def search(self, *, index: str, body: dict[str, Any]) -> dict[str, Any]:
        self.search_bodies.append(body)
        if "knn" in body.get("query", {}):
            return {"hits": {"hits": [{"_score": 0.99, "_source": doc} for doc in self.docs.values()]}}
        filters = body["query"]["bool"]["filter"]
        hits = [doc for doc in self.docs.values() if _matches_filters(doc, filters)]
        hits.sort(key=lambda d: d["ordinal"])
        return {"hits": {"hits": [{"_source": doc} for doc in hits]}}


def _matches_filters(doc: dict[str, Any], filters: list[dict[str, Any]]) -> bool:
    for f in filters:
        if "term" in f:
            k, v = next(iter(f["term"].items()))
            if doc.get(k) != v:
                return False
        elif "terms" in f:
            k, vals = next(iter(f["terms"].items()))
            if doc.get(k) not in vals:
                return False
    return True


def test_build_knn_vector_field_uses_faiss_cosinesimil():
    field = build_knn_vector_field(2560)
    assert field == {
        "type": "knn_vector",
        "dimension": 2560,
        "method": {
            "name": "hnsw",
            "engine": "faiss",
            "space_type": "cosinesimil",
            "parameters": {"ef_construction": 100, "m": 16},
        },
    }


def test_ensure_index_creates_and_adds_new_model_field_and_rejects_dim_mismatch():
    client = _FakeOpenSearchClient()
    store = OpenSearchChunkStore(client, index_name="rag_chunks")

    store.ensure_index(embedding_model="qwen3-embedding:4b-q8_0", dimension=2560)
    props = client.indices.mappings["rag_chunks"]["properties"]
    assert props["chunk_embedding_qwen3_embedding_4b_q8_0"]["dimension"] == 2560

    # Adding a second model adds its own knn_vector field via put_mapping.
    store.ensure_index(embedding_model="nomic-embed-text", dimension=768)
    assert props["chunk_embedding_nomic_embed_text"]["dimension"] == 768

    # Incompatible dimension for an existing field fails cleanly.
    with pytest.raises(OpenSearchStoreError, match="dimension mismatch"):
        store.ensure_index(embedding_model="qwen3-embedding:4b-q8_0", dimension=1536)


def test_upsert_cleans_up_partial_bulk_failure_without_touching_old_revision():
    client = _FakeOpenSearchClient()
    store = OpenSearchChunkStore(client, index_name="rag_chunks")
    store.ensure_index(embedding_model="m1", dimension=2)
    cfg = ChunkConfig(chunk_size=100, chunk_overlap=0)

    p_old = [Passage(0, "old text", 0, 8, 1, 1, ("H1",))]
    store.upsert_revision_chunks(
        corpus="c1", document="d1", source_path="a.md", revision="r1",
        config=cfg, passages=p_old, embedding_model="m1", embeddings=[[0.1, 0.2]],
    )
    assert store.count_current_passages("c1") == 1

    # Simulate bulk failure on batch 2 of >100 chunks for new revision r2.
    many = [Passage(i, f"p{i}", 0, 2, 1, 1, ()) for i in range(105)]
    vecs = [[0.3, 0.4] for _ in many]
    client.fail_on_bulk_call = 3  # 1st bulk was r1; 2nd is r2 batch 1; 3rd is r2 batch 2

    with pytest.raises(OpenSearchStoreError, match="bulk index failed"):
        store.upsert_revision_chunks(
            corpus="c1", document="d1", source_path="a.md", revision="r2",
            config=cfg, passages=many, embedding_model="m1", embeddings=vecs,
        )

    assert client.delete_by_query_calls == 1
    current = store.current_passages("d1")
    assert len(current) == 1
    assert current[0].revision_id == "r1"
    assert current[0].text == "old text"


def test_knn_search_targets_normalized_model_field():
    client = _FakeOpenSearchClient()
    store = OpenSearchChunkStore(client, index_name="rag_chunks")
    store.ensure_index(embedding_model="qwen3-embedding:4b-q8_0", dimension=2)
    cfg = ChunkConfig()
    store.upsert_revision_chunks(
        corpus="c1", document="d1", source_path="a.md", revision="r1",
        config=cfg, passages=[Passage(0, "hello", 0, 5, 1, 1, ())],
        embedding_model="qwen3-embedding:4b-q8_0", embeddings=[[0.5, 0.5]],
    )

    hits = store.knn_search([0.5, 0.5], embedding_model="qwen3-embedding:4b-q8_0", corpus="c1", k=3)
    assert len(hits) == 1
    knn_query = client.search_bodies[-1]["query"]["knn"]
    assert "chunk_embedding_qwen3_embedding_4b_q8_0" in knn_query


def test_store_persists_and_reads_page_and_parser_lineage():
    client = _FakeOpenSearchClient()
    store = OpenSearchChunkStore(client, index_name="rag_chunks")
    store.ensure_index(embedding_model="m1", dimension=2)
    cfg = ChunkConfig()
    store.upsert_revision_chunks(
        corpus="c1",
        document="d1",
        source_path="guide.pdf",
        revision="r1",
        config=cfg,
        passages=[Passage(0, "page body", 0, 9, 1, 1, ("Title",), start_page=2, end_page=3, parser="docling:ocr=0,lang=-,table=1")],
        embedding_model="m1",
        embeddings=[[0.5, 0.5]],
    )

    passages = store.current_passages("d1")
    assert len(passages) == 1
    assert passages[0].start_page == 2
    assert passages[0].end_page == 3
    assert passages[0].parser == "docling:ocr=0,lang=-,table=1"
