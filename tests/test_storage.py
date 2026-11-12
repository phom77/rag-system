from __future__ import annotations

import sqlite3

import pytest

from rag import storage
from rag.chunking import ChunkConfig
from rag.ingest import ingest_directory


def _table_counts(db_path) -> dict[str, int]:
    with sqlite3.connect(db_path) as conn:
        tables = ("corpora", "documents", "revisions", "chunk_configs", "chunks", "runs", "run_files")
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


def test_rerun_adds_no_document_revision_or_chunk_rows(write, db_path):
    write("doc.md", "# Title\n\nParagraph one.\n")

    first = ingest_directory(write.root, db_path)
    counts_after_first = _table_counts(db_path)

    second = ingest_directory(write.root, db_path)
    counts_after_second = _table_counts(db_path)

    assert first.counts["new"] == 1
    assert second.counts["unchanged"] == 1
    assert second.total_passages == first.total_passages
    for table in ("corpora", "documents", "revisions", "chunk_configs", "chunks"):
        assert counts_after_second[table] == counts_after_first[table]
    assert counts_after_second["runs"] == counts_after_first["runs"] + 1


def test_changed_file_switches_current_revision_without_duplicates(write, db_path):
    write("doc.md", "# Title\n\nFirst version.\n")
    ingest_directory(write.root, db_path)

    conn = storage.connect(db_path)
    doc_row = storage.find_documents(conn, "doc.md")[0]
    first_rev = doc_row["current_revision_id"]
    conn.close()

    write("doc.md", "# Title\n\nSecond version with different text.\n")
    report = ingest_directory(write.root, db_path)

    assert report.counts["updated"] == 1
    conn = storage.connect(db_path)
    try:
        doc_row = storage.find_documents(conn, "doc.md")[0]
        second_rev = doc_row["current_revision_id"]
        assert second_rev != first_rev
        passages = storage.current_passages(conn, doc_row["doc_id"])
        assert len(passages) == 1
        assert "Second version" in passages[0]["text"]
        assert passages[0]["revision_id"] == second_rev
        assert report.total_passages == 1
    finally:
        conn.close()


def test_fault_during_chunk_insert_rolls_back_and_preserves_previous_state(write, db_path, monkeypatch):
    write("doc.md", "# Title\n\nOriginal content.\n")
    ingest_directory(write.root, db_path)

    conn = storage.connect(db_path)
    before_doc = storage.find_documents(conn, "doc.md")[0]
    before_rev = before_doc["current_revision_id"]
    before_counts = _table_counts(db_path)
    conn.close()

    def broken_insert(*args, **kwargs):
        raise RuntimeError("injected chunk insert failure")

    monkeypatch.setattr(storage, "_insert_chunks", broken_insert)

    write("doc.md", "# Title\n\nUpdated content that fails.\n")
    report = ingest_directory(write.root, db_path)

    assert report.counts["failed"] == 1
    assert report.exit_code == 1
    after_counts = _table_counts(db_path)
    for table in ("documents", "revisions", "chunks"):
        assert after_counts[table] == before_counts[table]

    conn = storage.connect(db_path)
    try:
        after_doc = storage.find_documents(conn, "doc.md")[0]
        assert after_doc["current_revision_id"] == before_rev
        passages = storage.current_passages(conn, after_doc["doc_id"])
        assert len(passages) == 1
        assert "Original content." in passages[0]["text"]
    finally:
        conn.close()


def test_unknown_schema_user_version_is_refused(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA user_version = 999")

    with pytest.raises(storage.SchemaError, match="999"):
        storage.connect(db_path)


def test_non_empty_unversioned_database_is_refused(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE legacy (id INTEGER)")

    with pytest.raises(storage.SchemaError, match="version 0"):
        storage.connect(db_path)


def test_reconfiguring_chunk_size_updates_current_passages(write, db_path):
    write("doc.md", "# Title\n\n" + ("word " * 120))
    first = ingest_directory(write.root, db_path, config=ChunkConfig(chunk_size=1000, chunk_overlap=0))
    second = ingest_directory(write.root, db_path, config=ChunkConfig(chunk_size=200, chunk_overlap=20))

    assert first.total_passages == 1
    assert second.counts["updated"] == 1
    assert second.total_passages > 1
