from __future__ import annotations

import os
import sqlite3

from rag import storage
from rag.ingest import ingest_directory


def test_deleted_file_is_marked_removed_with_no_current_passages(write, db_path, fake_store, fake_embedder):
    write("keep.md", "# Keep\n\nStay here.\n")
    p2 = write("drop.md", "# Drop\n\nWill be deleted.\n")

    first = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)
    assert first.counts["new"] == 2
    assert first.total_passages == 2

    p2.unlink()
    second = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert second.counts["unchanged"] == 1
    assert second.counts["removed"] == 1
    assert second.total_passages == 1
    assert second.exit_code == 0

    conn = storage.connect(db_path)
    try:
        assert len(storage.find_documents(conn, "keep.md")) == 1
        assert storage.find_documents(conn, "drop.md") == []
    finally:
        conn.close()


def test_mixed_valid_and_invalid_folder_exits_1_and_stores_valid_files(write, db_path, fake_store, fake_embedder):
    write("good.md", "# Good\n\nValid Vietnamese: xin chào thế giới.\n")
    write("bad-utf8.md", b"\xff\xfe invalid utf8")
    write("empty.md", "   \n\t  ")
    os.symlink(write.root / "good.md", write.root / "link.md")

    report = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert report.counts["new"] == 1
    assert report.counts["rejected"] == 2
    assert report.counts["skipped"] == 1
    assert report.total_passages == 1
    assert report.exit_code == 1

    with sqlite3.connect(db_path) as conn:
        run_files = conn.execute(
            "SELECT source_path, outcome, reason FROM run_files ORDER BY source_path"
        ).fetchall()
    outcomes = {path: (outcome, reason) for path, outcome, reason in run_files}
    assert outcomes["good.md"][0] == "new"
    assert outcomes["bad-utf8.md"][0] == "rejected"
    assert "UTF-8" in outcomes["bad-utf8.md"][1]
    assert outcomes["empty.md"][0] == "rejected"
    assert "no readable text" in outcomes["empty.md"][1]
    assert outcomes["link.md"][0] == "skipped"
