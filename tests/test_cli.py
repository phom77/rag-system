from __future__ import annotations

import io
import json
import shutil
import sqlite3
import subprocess
import sys

from conftest import SAMPLE_CORPUS, FakeChunkStore, FakeEmbedder
from rag import cli
from rag.llm import LLMError


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "rag", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_ingest_and_show_on_sample_corpus(tmp_path, db_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    store = FakeChunkStore()
    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli.EmbeddingConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli, "OpenAICompatibleEmbedder", lambda _cfg: embedder)
    embedder.close = lambda: None  # type: ignore[method-assign]

    code = cli.main(
        [
            "ingest",
            str(corpus),
            "--db",
            str(db_path),
            "--chunk-size",
            "450",
            "--chunk-overlap",
            "50",
        ]
    )
    ingest_out = capsys.readouterr().out
    assert code == 0
    assert "new: 3" in ingest_out
    assert "current passages:" in ingest_out
    assert "Dữ liệu tổng hợp" not in ingest_out
    assert "Hệ thống nhận tài liệu Markdown" not in ingest_out

    show_code = cli.main(["show", "huong-dan-van-hanh.md", "--db", str(db_path)])
    show_out = capsys.readouterr().out
    assert show_code == 0
    assert "huong-dan-van-hanh.md" in show_out
    assert "embedding qwen3-embedding:4b-q8_0" in show_out
    assert "headings: Hướng dẫn vận hành kho tài liệu" in show_out
    assert "Hệ thống nhận tài liệu Markdown" in show_out


def test_cli_no_embed_allows_chunk_indexing_without_embedding_url(write, db_path, monkeypatch, capsys):
    write("valid.md", "# Valid\n\nContent.\n")
    write("bad.md", b"\x80\x81")
    store = FakeChunkStore()
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)

    code = cli.main(["ingest", str(write.root), "--db", str(db_path), "--no-embed"])
    out = capsys.readouterr().out
    assert code == 1
    assert "new: 1" in out
    assert "rejected: 1" in out
    assert "bad.md: invalid UTF-8" in out


def test_cli_missing_directory_exits_2_without_creating_db(tmp_path, db_path):
    missing = tmp_path / "does-not-exist"
    result = _run_cli("ingest", str(missing), "--db", str(db_path))

    assert result.returncode == 2
    assert "not a directory" in result.stderr
    assert not db_path.exists()


def test_cli_unknown_schema_version_exits_2(write, db_path, monkeypatch, capsys):
    write("doc.md", "# Doc\n\nBody.\n")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA user_version = 42")

    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: FakeChunkStore())
    code = cli.main(["ingest", str(write.root), "--db", str(db_path), "--no-embed"])
    err = capsys.readouterr().err

    assert code == 2
    assert "42" in err


def test_cli_search_outputs_ranked_hits_with_lineage(tmp_path, db_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    store = FakeChunkStore()
    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli.EmbeddingConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli, "OpenAICompatibleEmbedder", lambda _cfg: embedder)
    embedder.close = lambda: None  # type: ignore[method-assign]

    assert cli.main(["ingest", str(corpus), "--db", str(db_path)]) == 0
    capsys.readouterr()

    code = cli.main(["search", "tài liệu Markdown", "--db", str(db_path), "--k", "2"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Search corpus:" in out
    assert "score " in out
    assert "lines " in out
    assert "rev " in out
    assert "headings:" in out


def test_cli_search_rejects_ambiguous_corpora_and_missing_db(tmp_path, db_path, monkeypatch, capsys):
    store = FakeChunkStore()
    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli.EmbeddingConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli, "OpenAICompatibleEmbedder", lambda _cfg: embedder)
    embedder.close = lambda: None  # type: ignore[method-assign]

    missing_code = cli.main(["search", "hello", "--db", str(db_path)])
    missing_err = capsys.readouterr().err
    assert missing_code == 2
    assert "database not found" in missing_err

    c1 = tmp_path / "c1"
    c2 = tmp_path / "c2"
    c1.mkdir()
    c2.mkdir()
    (c1 / "a.md").write_text("# A\n\nAlpha.\n", encoding="utf-8")
    (c2 / "b.md").write_text("# B\n\nBeta.\n", encoding="utf-8")

    assert cli.main(["ingest", str(c1), "--db", str(db_path)]) == 0
    assert cli.main(["ingest", str(c2), "--db", str(db_path)]) == 0
    capsys.readouterr()

    ambig_code = cli.main(["search", "Alpha", "--db", str(db_path)])
    ambig_err = capsys.readouterr().err
    assert ambig_code == 2
    assert "multiple corpora exist" in ambig_err

    scoped_code = cli.main(["search", "Alpha", "--db", str(db_path), "--root", str(c1)])
    scoped_out = capsys.readouterr().out
    assert scoped_code == 0
    assert "a.md" in scoped_out
    assert "b.md" not in scoped_out


class _FakeCliLLM:
    def __init__(self, responses: list[object], model: str = "fake-llm:7b") -> None:
        self.model = model
        self._responses = list(responses)
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return str(item)

    def close(self) -> None:
        pass


def _wire_fake_services(monkeypatch, store: FakeChunkStore, embedder: FakeEmbedder, llm: _FakeCliLLM) -> None:
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli.EmbeddingConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli.LLMConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli, "OpenAICompatibleEmbedder", lambda _cfg: embedder)
    monkeypatch.setattr(cli, "OpenAICompatibleLLM", lambda _cfg: llm)
    embedder.close = lambda: None  # type: ignore[method-assign]


def test_cli_ask_one_shot_answered_no_answer_and_errors(tmp_path, db_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    store = FakeChunkStore()
    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    llm = _FakeCliLLM(
        [
            json.dumps({"status": "answered", "answer": "Hệ thống nhận tài liệu Markdown.", "citations": ["C1"]}),
            json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []}),
            LLMError("LLM endpoint returned HTTP 503"),
        ]
    )
    _wire_fake_services(monkeypatch, store, embedder, llm)

    assert cli.main(["ingest", str(corpus), "--db", str(db_path)]) == 0
    capsys.readouterr()

    # Supported answer
    code_ok = cli.main(["ask", "Hệ thống nhận gì?", "--db", str(db_path)])
    out_ok = capsys.readouterr().out
    assert code_ok == 0
    assert "Answer:" in out_ok
    assert "Hệ thống nhận tài liệu Markdown." in out_ok
    assert "Citations:" in out_ok
    assert "[C1]" in out_ok

    # Explicit no-answer
    code_no = cli.main(["ask", "Chính sách lương?", "--db", str(db_path)])
    out_no = capsys.readouterr().out
    assert code_no == 0
    assert "[No answer]" in out_no

    # Dependency failure exits 3
    code_dep = cli.main(["ask", "Câu hỏi lỗi?", "--db", str(db_path)])
    err_dep = capsys.readouterr().err
    assert code_dep == 3
    assert "HTTP 503" in err_dep

    # Blank prompt exits 2 without calling embedder or LLM
    calls_before = (len(embedder.calls), llm.calls)
    code_blank = cli.main(["ask", "   ", "--db", str(db_path)])
    err_blank = capsys.readouterr().err
    assert code_blank == 2
    assert "empty" in err_blank
    assert (len(embedder.calls), llm.calls) == calls_before


def test_cli_interactive_ask_and_chat_recover_after_error_and_exit_cleanly(
    tmp_path, db_path, monkeypatch, capsys
):
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    store = FakeChunkStore()
    embedder = FakeEmbedder(model="qwen3-embedding:4b-q8_0", dimension=4)
    llm = _FakeCliLLM(
        [
            LLMError("temporary timeout"),
            json.dumps({"status": "answered", "answer": "Đã khôi phục.", "citations": ["C1"]}),
            json.dumps({"status": "answered", "answer": "Phiên chat hoạt động.", "citations": ["C1"]}),
        ]
    )
    _wire_fake_services(monkeypatch, store, embedder, llm)

    assert cli.main(["ingest", str(corpus), "--db", str(db_path)]) == 0
    capsys.readouterr()

    # Interactive `rag ask` (no prompt): blank line -> error -> valid prompt -> /exit
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n   \nCâu 1?\nCâu 2?\n/exit\n"))
    ask_code = cli.main(["ask", "--db", str(db_path)])
    captured_ask = capsys.readouterr()
    assert ask_code == 0
    assert "Interactive RAG Q&A" in captured_ask.out
    assert "temporary timeout" in captured_ask.err
    assert "Đã khôi phục." in captured_ask.out
    assert "Bye." in captured_ask.out

    # Interactive `rag chat` exiting via EOF
    monkeypatch.setattr(sys, "stdin", io.StringIO("Câu chat?\n"))
    chat_code = cli.main(["chat", "--db", str(db_path)])
    captured_chat = capsys.readouterr()
    assert chat_code == 0
    assert "Phiên chat hoạt động." in captured_chat.out


def test_cli_multi_format_ingest_skips_unchanged_pdf_and_formats_page_citations(
    write, db_path, monkeypatch, capsys
):
    import httpx

    from rag import ingest as ingest_mod
    from rag.docling_client import DoclingServeClient

    write("readme.md", "# Readme\n\nMarkdown note.\n")
    write("memo.txt", "Plain text memo.\n")
    write("manual.pdf", b"%PDF-1.4\nfake")

    docling_requests: list[str] = []

    def docling_handler(request: httpx.Request) -> httpx.Response:
        docling_requests.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "status": "success",
                "document": {
                    "json_content": {
                        "texts": [
                            {"label": "section_header", "level": 1, "text": "Quy định", "prov": [{"page_no": 2}]},
                            {"label": "text", "text": "Nghỉ phép năm 12 ngày.", "prov": [{"page_no": 2}]},
                        ]
                    }
                },
            },
        )

    class _PageKeywordEmbedder:
        model = "qwen3-embedding:4b-q8_0"
        dimension = 3

        def embed_texts(self, texts):
            return [
                [1.0, 0.1, 0.1] if ("nghỉ phép" in t.lower() or "quy định" in t.lower()) else [0.1, 1.0, 0.1]
                for t in texts
            ]

        def close(self) -> None:
            pass

    store = FakeChunkStore()
    embedder = _PageKeywordEmbedder()
    llm = _FakeCliLLM(
        [
            json.dumps(
                {
                    "status": "answered",
                    "answer": "Nhân viên được nghỉ phép năm 12 ngày.",
                    "citations": ["C1"],
                }
            )
        ]
    )
    _wire_fake_services(monkeypatch, store, embedder, llm)
    monkeypatch.setattr(
        ingest_mod,
        "DoclingServeClient",
        lambda cfg: DoclingServeClient(cfg, client=httpx.Client(transport=httpx.MockTransport(docling_handler))),
    )

    first_code = cli.main(["ingest", str(write.root), "--db", str(db_path)])
    first_out = capsys.readouterr().out
    assert first_code == 0
    assert "new: 3" in first_out
    assert docling_requests == ["/v1/convert/file"]

    # Re-ingest unchanged folder must not call docling-serve again.
    second_code = cli.main(["ingest", str(write.root), "--db", str(db_path)])
    second_out = capsys.readouterr().out
    assert second_code == 0
    assert "unchanged: 3" in second_out
    assert docling_requests == ["/v1/convert/file"]

    show_code = cli.main(["show", "manual.pdf", "--db", str(db_path)])
    show_out = capsys.readouterr().out
    assert show_code == 0
    assert "page 2" in show_out

    search_code = cli.main(["search", "nghỉ phép", "--db", str(db_path), "--k", "1"])
    search_out = capsys.readouterr().out
    assert search_code == 0
    assert "manual.pdf  page 2" in search_out

    ask_code = cli.main(["ask", "Nghỉ phép năm bao nhiêu ngày?", "--db", str(db_path), "--k", "1"])
    ask_out = capsys.readouterr().out
    assert ask_code == 0
    assert "manual.pdf  page 2" in ask_out


def test_cli_eval_retrieval_only_full_qa_with_judge_and_manifest_mismatch(
    tmp_path, db_path, monkeypatch, capsys
):
    import hashlib

    import httpx

    from rag import ingest as ingest_mod
    from rag.docling_client import DoclingServeClient

    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_bytes = b"%PDF-1.4\nPaper A"
    (papers_dir / "paper-a.pdf").write_bytes(pdf_bytes)
    sha = hashlib.sha256(pdf_bytes).hexdigest()

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_id": "papers-test-v1",
                "papers": [{"source_path": "paper-a.pdf", "title": "Paper A", "sha256": sha}],
            }
        ),
        encoding="utf-8",
    )

    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "query_id": "q1",
                        "query": "What BLEU score was reported?",
                        "slice": "table",
                        "answerability": "answerable",
                        "relevant": [{"source_path": "paper-a.pdf", "pages": [8], "grade": 2}],
                    }
                ),
                json.dumps(
                    {
                        "query_id": "q2",
                        "query": "What is the office Wi-Fi password?",
                        "slice": "unanswerable",
                        "answerability": "unanswerable",
                        "relevant": [],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    def docling_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "document": {
                    "json_content": {
                        "texts": [
                            {"label": "section_header", "level": 1, "text": "Results", "prov": [{"page_no": 8}]},
                            {"label": "text", "text": "Reported BLEU score is 28.4.", "prov": [{"page_no": 8}]},
                        ]
                    }
                },
            },
        )

    class _EvalEmbedder:
        model = "qwen3-embedding:4b-q8_0"
        dimension = 3

        def embed_texts(self, texts):
            return [
                [1.0, 0.1, 0.1] if "bleu" in t.lower() else [0.1, 1.0, 0.1]
                for t in texts
            ]

        def close(self) -> None:
            pass

    store = FakeChunkStore()
    embedder = _EvalEmbedder()
    qa_llm = _FakeCliLLM(
        [
            json.dumps({"status": "answered", "answer": "28.4 BLEU.", "citations": ["C1"]}),
            json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []}),
        ],
        model="qa-llm:7b",
    )
    judge_llm = _FakeCliLLM(
        [json.dumps({"groundedness": "supported", "useful": True, "rationale": "Grounded."})],
        model="judge-llm:14b",
    )
    llm_queue = [qa_llm, judge_llm]

    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli.EmbeddingConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(cli.LLMConfig, "from_env", classmethod(lambda cls, **_kw: object()))
    monkeypatch.setattr(
        cli.JudgeConfig,
        "from_env",
        classmethod(lambda cls, **_kw: type("_J", (), {"to_llm_config": lambda self: object()})()),
    )
    monkeypatch.setattr(cli, "OpenAICompatibleEmbedder", lambda _cfg: embedder)
    monkeypatch.setattr(cli, "OpenAICompatibleLLM", lambda _cfg: llm_queue.pop(0))
    monkeypatch.setattr(
        ingest_mod,
        "DoclingServeClient",
        lambda cfg: DoclingServeClient(cfg, client=httpx.Client(transport=httpx.MockTransport(docling_handler))),
    )

    assert cli.main(["ingest", str(papers_dir), "--db", str(db_path)]) == 0
    capsys.readouterr()

    # Retrieval-only evaluation
    ret_code = cli.main(
        [
            "eval",
            "--dataset",
            str(dataset_path),
            "--manifest",
            str(manifest_path),
            "--papers-dir",
            str(papers_dir),
            "--verify-manifest",
            "--db",
            str(db_path),
            "--k",
            "1",
            "--retrieval-only",
        ]
    )
    ret_out = capsys.readouterr().out
    assert ret_code == 0
    assert "Recall@1=1.0000" in ret_out
    assert "qa: NOT MEASURED" in ret_out

    # Full Q&A + Judge evaluation with report files
    out_json = tmp_path / "reports" / "out.json"
    out_md = tmp_path / "reports" / "out.md"
    full_code = cli.main(
        [
            "eval",
            "--dataset",
            str(dataset_path),
            "--manifest",
            str(manifest_path),
            "--papers-dir",
            str(papers_dir),
            "--verify-manifest",
            "--db",
            str(db_path),
            "--k",
            "1",
            "--judge",
            "--out-json",
            str(out_json),
            "--out-md",
            str(out_md),
        ]
    )
    full_out = capsys.readouterr().out
    assert full_code == 0
    assert "answerable_coverage=1.0000" in full_out
    assert "abstention=1.0000" in full_out
    assert "supported=1.0000" in full_out
    assert "MRR@1=1.0000" in full_out
    assert "FullRecall@1=1.0000" in full_out
    assert "AllSrcCit=1.0000" in full_out
    assert out_json.is_file()
    assert out_md.is_file()

    # Slice filter restricts queries and prints active filters
    filt_code = cli.main(
        [
            "eval",
            "--dataset",
            str(dataset_path),
            "--manifest",
            str(manifest_path),
            "--db",
            str(db_path),
            "--k",
            "1",
            "--slice",
            "table",
            "--retrieval-only",
        ]
    )
    filt_out = capsys.readouterr().out
    assert filt_code == 0
    assert "queries=1" in filt_out
    assert "filters: slice=table" in filt_out

    # Empty filter match exits 2
    empty_code = cli.main(
        [
            "eval",
            "--dataset",
            str(dataset_path),
            "--manifest",
            str(manifest_path),
            "--db",
            str(db_path),
            "--split",
            "dev",
            "--retrieval-only",
        ]
    )
    empty_err = capsys.readouterr().err
    assert empty_code == 2
    assert "no queries matched" in empty_err

    # Manifest SHA mismatch exits 2 before retrieval
    (papers_dir / "paper-a.pdf").write_bytes(b"%PDF-1.4\nModified")
    bad_code = cli.main(
        [
            "eval",
            "--dataset",
            str(dataset_path),
            "--manifest",
            str(manifest_path),
            "--papers-dir",
            str(papers_dir),
            "--verify-manifest",
            "--db",
            str(db_path),
            "--retrieval-only",
        ]
    )
    bad_err = capsys.readouterr().err
    assert bad_code == 2
    assert "SHA-256 mismatch" in bad_err


def test_cli_serve_invokes_uvicorn_with_server_config(tmp_path, monkeypatch):
    import uvicorn

    recorded: dict[str, object] = {}

    def fake_run(app, *, host: str, port: int) -> None:
        recorded["app"] = app
        recorded["host"] = host
        recorded["port"] = port

    monkeypatch.setattr(uvicorn, "run", fake_run)
    code = cli.main(
        [
            "serve",
            "--db",
            str(tmp_path / "rag.sqlite3"),
            "--host",
            "0.0.0.0",
            "--port",
            "8123",
            "--upload-dir",
            str(tmp_path / "uploads"),
        ]
    )
    assert code == 0
    assert recorded["host"] == "0.0.0.0"
    assert recorded["port"] == 8123
    assert recorded["app"] is not None


def test_cli_gdrive_status_disconnect_and_ingest(tmp_path, db_path, monkeypatch, capsys):
    import time
    from urllib.parse import parse_qs, urlparse

    import httpx

    from rag.config import GoogleDriveConfig
    from rag.gdrive import FOLDER_MIME_TYPE, GoogleDriveClient, GoogleOAuthClient, OAuthToken

    token_path = tmp_path / "gdrive_token.json"
    cfg = GoogleDriveConfig(
        client_id="cli-client-id",
        client_secret="cli-super-secret",
        token_path=token_path,
    )
    folder_id = "folder_cli_123456"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(f"https://www.googleapis.com/drive/v3/files/{folder_id}?"):
            return httpx.Response(
                200,
                json={"id": folder_id, "name": "CLIFolder", "mimeType": FOLDER_MIME_TYPE, "trashed": False},
            )
        if url.startswith("https://www.googleapis.com/drive/v3/files?"):
            q = parse_qs(urlparse(url).query).get("q", [""])[0]
            if f"'{folder_id}' in parents" in q:
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            {"id": "cli_md_111111", "name": "hello.md", "mimeType": "text/markdown", "size": "24"},
                        ]
                    },
                )
        if "/files/cli_md_111111?" in url:
            return httpx.Response(200, content=b"# Hello\n\nCLI Drive body.")
        if url.startswith("https://oauth2.googleapis.com/revoke"):
            return httpx.Response(200)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    oauth_factory = lambda: GoogleOAuthClient(cfg, transport=transport)  # noqa: E731
    oauth_seed = oauth_factory()
    oauth_seed.token_store.save(
        OAuthToken(
            access_token="tok-cli",
            refresh_token="ref-cli",
            expires_at=time.time() + 3600,
            account_email="cli-user@example.com",
        )
    )
    oauth_seed.close()

    store = FakeChunkStore()
    monkeypatch.setattr(cli, "_build_chunk_store", lambda _args: store)
    monkeypatch.setattr(cli, "_build_gdrive_oauth", oauth_factory)
    monkeypatch.setattr(
        cli,
        "_build_gdrive_client",
        lambda oauth: GoogleDriveClient(oauth, transport=transport, retry_base_delay=0.0),
    )

    assert cli.main(["gdrive", "status"]) == 0
    status_out = capsys.readouterr().out
    assert "connected: True" in status_out
    assert "cli-user@example.com" in status_out
    assert "cli-super-secret" not in status_out

    assert cli.main(["gdrive", "ingest", folder_id, "--db", str(db_path), "--no-embed"]) == 0
    ingest_out = capsys.readouterr().out
    assert f"gdrive://{folder_id}" in ingest_out
    assert "new: 1" in ingest_out

    assert cli.main(["show", "hello.md", "--db", str(db_path), "--root", f"gdrive://{folder_id}"]) == 0
    show_out = capsys.readouterr().out
    assert "CLI Drive body." in show_out

    assert cli.main(["gdrive", "disconnect"]) == 0
    disc_out = capsys.readouterr().out
    assert "Disconnected Google Drive." in disc_out
    assert not token_path.exists()

    # Unauthenticated ingest exits 2.
    unauth_code = cli.main(["gdrive", "ingest", folder_id, "--db", str(db_path), "--no-embed"])
    unauth_err = capsys.readouterr().err
    assert unauth_code == 2
    assert "not connected" in unauth_err
