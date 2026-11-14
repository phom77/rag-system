from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys

from conftest import SAMPLE_CORPUS


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "rag", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_ingest_and_show_on_sample_corpus(tmp_path, db_path):
    corpus = tmp_path / "corpus"
    shutil.copytree(SAMPLE_CORPUS, corpus)

    ingest = _run_cli(
        "ingest",
        str(corpus),
        "--db",
        str(db_path),
        "--chunk-size",
        "450",
        "--chunk-overlap",
        "50",
    )
    assert ingest.returncode == 0
    assert "new: 2" in ingest.stdout
    assert "current passages:" in ingest.stdout
    # Summary must not leak document text.
    assert "Dữ liệu tổng hợp" not in ingest.stdout
    assert "Hệ thống nhận tài liệu Markdown" not in ingest.stdout

    show = _run_cli("show", "huong-dan-van-hanh.md", "--db", str(db_path))
    assert show.returncode == 0
    assert "huong-dan-van-hanh.md" in show.stdout
    assert "headings: Hướng dẫn vận hành kho tài liệu" in show.stdout
    assert "Hệ thống nhận tài liệu Markdown" in show.stdout


def test_cli_mixed_folder_exits_1_and_reports_reasons(write, db_path):
    write("valid.md", "# Valid\n\nContent.\n")
    write("bad.md", b"\x80\x81")

    result = _run_cli("ingest", str(write.root), "--db", str(db_path))

    assert result.returncode == 1
    assert "new: 1" in result.stdout
    assert "rejected: 1" in result.stdout
    assert "bad.md: invalid UTF-8" in result.stdout


def test_cli_missing_directory_exits_2_without_creating_db(tmp_path, db_path):
    missing = tmp_path / "does-not-exist"
    result = _run_cli("ingest", str(missing), "--db", str(db_path))

    assert result.returncode == 2
    assert "not a directory" in result.stderr
    assert not db_path.exists()


def test_cli_unknown_schema_version_exits_2(write, db_path):
    write("doc.md", "# Doc\n\nBody.\n")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA user_version = 42")

    result = _run_cli("ingest", str(write.root), "--db", str(db_path))

    assert result.returncode == 2
    assert "42" in result.stderr
