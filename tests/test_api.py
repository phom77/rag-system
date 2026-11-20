from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from rag.api import create_app
from rag.config import ServerConfig
from rag.docling_client import DoclingConversionResult, ExtractedPage
from rag.llm import ChatMessage, LLMError

from conftest import FakeChunkStore, FakeEmbedder


class _FakeDoclingClient:
    def __init__(self, healthy: bool = True) -> None:
        self._healthy = healthy
        self.parser_key = "docling:ocr=0,lang=-,table=1"

    def health(self) -> bool:
        return self._healthy

    def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
        return DoclingConversionResult(
            pages=(ExtractedPage(page_no=1, text=f"# {filename}\n\nExtracted PDF text."),),
            full_text=f"# {filename}\n\nExtracted PDF text.",
            parser_key=self.parser_key,
        )


class _FakeApiLLM:
    def __init__(self, responses: list[object], model: str = "api-llm:7b") -> None:
        self.model = model
        self._responses = list(responses)

    def complete(self, messages: list[ChatMessage]) -> str:
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return str(item)


def _build_test_client(
    tmp_path: Path,
    *,
    store: FakeChunkStore | None = None,
    embedder: object | None = None,
    llm_list: list[object] | None = None,
    docling: _FakeDoclingClient | None = None,
) -> tuple[TestClient, FakeChunkStore, Path]:
    db_path = tmp_path / "db" / "rag.sqlite3"
    upload_dir = tmp_path / "uploads"
    chunk_store = store or FakeChunkStore()
    emb = embedder or FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    d_client = docling or _FakeDoclingClient(healthy=False)
    llms = list(llm_list or [])

    app = create_app(
        db_path=db_path,
        server_config=ServerConfig(
            cors_origins=("http://localhost:3000",),
            upload_dir=upload_dir,
        ),
        chunk_store_factory=lambda: chunk_store,
        embedder_factory=lambda _model=None: emb,  # type: ignore[arg-type,return-value]
        llm_factory=lambda _m=None, _t=None, _mt=None: llms.pop(0),  # type: ignore[return-value]
        judge_llm_factory=lambda _m=None: llms.pop(0),  # type: ignore[return-value]
        docling_client_factory=lambda _cfg: d_client,  # type: ignore[return-value]
    )
    return TestClient(app), chunk_store, upload_dir


def test_health_and_cors_redact_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENSEARCH_PASSWORD", "SecretPass!123")
    monkeypatch.setenv("RAG_EMBEDDING_API_KEY", "sk-emb-secret-999")
    monkeypatch.setenv("RAG_LLM_API_KEY", "sk-llm-secret-999")
    monkeypatch.setenv("RAG_EMBEDDING_BASE_URL", "https://emb.ngrok.app/v1")
    monkeypatch.setenv("RAG_LLM_MODEL", "qwen2.5:7b")

    client, _, _ = _build_test_client(tmp_path, docling=_FakeDoclingClient(healthy=False))
    resp = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    data = resp.json()
    assert data["opensearch"] == "ok"
    assert data["docling"] == "unreachable"
    assert data["sqlite"] == "not_initialized"
    assert data["embedding_configured"] is True
    assert data["llm_configured"] is True
    raw = json.dumps(data)
    assert "SecretPass!123" not in raw
    assert "sk-emb-secret-999" not in raw
    assert "sk-llm-secret-999" not in raw


def test_corpora_documents_chunks_and_delete_lifecycle(tmp_path):
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    (corpus_dir / "a.md").write_text("# A\n\nAlpha content.\n", encoding="utf-8")
    (corpus_dir / "b.txt").write_text("Beta plain text.\n", encoding="utf-8")

    client, store, _ = _build_test_client(tmp_path)
    assert client.get("/api/v1/corpora").json() == []
    assert client.get("/api/v1/documents").json()["total"] == 0

    # Missing directory returns 400
    bad_dir = client.post("/api/v1/ingest/directory", json={"directory": str(tmp_path / "missing")})
    assert bad_dir.status_code == 400

    ing = client.post("/api/v1/ingest/directory", json={"directory": str(corpus_dir)})
    assert ing.status_code == 200
    assert ing.json()["counts"]["new"] == 2

    corpora = client.get("/api/v1/corpora").json()
    assert len(corpora) == 1
    assert corpora[0]["active_documents"] == 2
    cid = corpora[0]["corpus_id"]

    page = client.get(f"/api/v1/documents?corpus_id={cid}&limit=1&offset=0").json()
    assert page["total"] == 2
    assert len(page["items"]) == 1
    doc_id = page["items"][0]["doc_id"]

    chunks_resp = client.get(f"/api/v1/documents/{doc_id}/chunks")
    assert chunks_resp.status_code == 200
    assert len(chunks_resp.json()["chunks"]) == 1
    assert "Alpha content." in chunks_resp.json()["chunks"][0]["text"]

    del_resp = client.delete(f"/api/v1/documents/{doc_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "removed"
    assert store.current_passages(doc_id) == []
    assert client.get(f"/api/v1/documents/{doc_id}/chunks").status_code == 404


def test_upload_ingest_sanitizes_paths_rejects_oversized_and_cleans_on_delete(tmp_path):
    client, _, upload_dir = _build_test_client(tmp_path, docling=_FakeDoclingClient(healthy=True))

    files = [
        ("files", ("../evil/guide.md", b"# Guide\n\nSafe content.\n", "text/markdown")),
        ("files", ("paper.pdf", b"%PDF-1.4\nbody", "application/pdf")),
        ("files", ("huge.txt", b"x" * 200, "text/plain")),
        ("files", ("malware.exe", b"MZ", "application/octet-stream")),
    ]
    resp = client.post(
        "/api/v1/ingest/upload",
        data={"corpus_name": "my_papers", "max_bytes": "100"},
        files=files,
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["counts"]["new"] == 2
    assert payload["counts"]["rejected"] == 2
    outcomes = {f["source_path"]: f["outcome"] for f in payload["files"]}
    assert outcomes["guide.md"] == "new"
    assert outcomes["paper.pdf"] == "new"
    assert outcomes["huge.txt"] == "rejected"
    assert outcomes["malware.exe"] == "rejected"
    assert (upload_dir / "my_papers" / "guide.md").is_file()
    assert not (upload_dir / "my_papers" / "huge.txt").exists()

    docs = client.get("/api/v1/documents").json()["items"]
    guide_doc = next(d for d in docs if d["source_path"] == "guide.md")
    assert client.delete(f"/api/v1/documents/{guide_doc['doc_id']}").status_code == 200
    assert not (upload_dir / "my_papers" / "guide.md").exists()


def test_search_ask_and_eval_endpoints(tmp_path):
    corpus_dir = tmp_path / "papers"
    corpus_dir.mkdir()
    (corpus_dir / "paper.pdf").write_bytes(b"%PDF-1.4\npaper")

    class _KeywordApiEmbedder:
        model = "qwen3-embedding:4b-q8_0"
        dimension = 3

        def embed_texts(self, texts):
            return [
                [1.0, 0.1, 0.1] if "bleu" in t.lower() else [0.1, 1.0, 0.1]
                for t in texts
            ]

    class _DoclingPaperStub(_FakeDoclingClient):
        def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
            return DoclingConversionResult(
                pages=(ExtractedPage(page_no=8, text="# Results\n\nWMT 2014 achieved 28.4 BLEU."),),
                full_text="# Results\n\nWMT 2014 achieved 28.4 BLEU.",
                parser_key=self.parser_key,
            )

    llms = [
        _FakeApiLLM([json.dumps({"status": "answered", "answer": "28.4 BLEU.", "citations": ["C1"]})]),
        _FakeApiLLM([json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []})]),
        _FakeApiLLM([LLMError("LLM timeout")]),
    ]
    client, _, _ = _build_test_client(
        tmp_path,
        embedder=_KeywordApiEmbedder(),
        llm_list=llms,
        docling=_DoclingPaperStub(),
    )

    assert client.post("/api/v1/ingest/directory", json={"directory": str(corpus_dir)}).status_code == 200
    corpus_id = client.get("/api/v1/corpora").json()[0]["corpus_id"]

    # Search
    search_resp = client.post(
        "/api/v1/search",
        json={"query": "BLEU score", "corpus_id": corpus_id, "k": 1},
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["hits"]
    assert len(hits) == 1
    assert hits[0]["source_path"] == "paper.pdf"
    assert hits[0]["start_page"] == 8

    # Empty search returns 400
    assert client.post("/api/v1/search", json={"query": "   "}).status_code == 400

    # Ask: answered (200)
    ask_ok = client.post("/api/v1/ask", json={"question": "What BLEU score?", "corpus_id": corpus_id, "k": 1})
    assert ask_ok.status_code == 200
    ok_data = ask_ok.json()
    assert ok_data["status"] == "answered"
    assert ok_data["citations"][0]["start_page"] == 8
    assert "28.4 BLEU" in ok_data["citations"][0]["text"]

    # Ask: no_answer (200)
    ask_no = client.post("/api/v1/ask", json={"question": "Salary policy?", "corpus_id": corpus_id, "k": 1})
    assert ask_no.status_code == 200
    assert ask_no.json()["status"] == "no_answer"

    # Ask: LLM dependency error (503)
    ask_err = client.post("/api/v1/ask", json={"question": "BLEU?", "corpus_id": corpus_id, "k": 1})
    assert ask_err.status_code == 503

    # Eval retrieval-only with optional metadata and filters
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "query_id": "q1",
                        "query": "What BLEU score?",
                        "slice": "table",
                        "answerability": "answerable",
                        "difficulty": "hard",
                        "language": "en",
                        "split": "dev",
                        "relevant": [{"source_path": "paper.pdf", "pages": [8], "grade": 2}],
                    }
                ),
                json.dumps(
                    {
                        "query_id": "q2",
                        "query": "Unrelated salary policy?",
                        "slice": "unanswerable",
                        "answerability": "unanswerable",
                        "difficulty": "medium",
                        "language": "en",
                        "split": "test",
                        "relevant": [],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    eval_resp = client.post(
        "/api/v1/eval",
        json={
            "dataset_path": str(dataset_path),
            "corpus_id": corpus_id,
            "k": 1,
            "retrieval_only": True,
            "split": "dev",
        },
    )
    assert eval_resp.status_code == 200
    eval_data = eval_resp.json()
    assert eval_data["overall"]["total_queries"] == 1
    assert eval_data["overall"]["mean_recall_at_k"] == 1.0
    assert eval_data["overall"]["mean_mrr_at_k"] == 1.0
    assert eval_data["overall"]["mean_full_evidence_recall_at_k"] == 1.0
    assert eval_data["filters"] == {"split": "dev"}
    assert "qa_metrics" in eval_data["unmeasured_metrics"]

    # Unmatched filter returns 400
    bad_filt = client.post(
        "/api/v1/eval",
        json={
            "dataset_path": str(dataset_path),
            "corpus_id": corpus_id,
            "k": 1,
            "retrieval_only": True,
            "language": "vi",
        },
    )
    assert bad_filt.status_code == 400
