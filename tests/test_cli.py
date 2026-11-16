from __future__ import annotations

import io
import json
import shutil
import sqlite3
import subprocess
import sys

from rag import cli
from rag.llm import LLMError

from conftest import SAMPLE_CORPUS, FakeChunkStore, FakeEmbedder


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
    assert "new: 2" in ingest_out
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
