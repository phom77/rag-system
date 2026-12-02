from __future__ import annotations

import sqlite3

import pytest

from conftest import FakeEmbedder
from rag import storage
from rag.chunking import ChunkConfig
from rag.ingest import ingest_directory


def _table_counts(db_path) -> dict[str, int]:
    with sqlite3.connect(db_path) as conn:
        tables = ("corpora", "documents", "revisions", "chunk_configs", "runs", "run_files")
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


def test_sqlite_v2_schema_has_no_chunks_table(db_path):
    conn = storage.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        assert "chunks" not in tables
        assert {"corpora", "documents", "revisions", "chunk_configs", "runs", "run_files"} <= tables
        assert conn.execute("PRAGMA user_version").fetchone()[0] == storage.SCHEMA_VERSION
    finally:
        conn.close()


def test_v1_database_migrates_to_v2_and_drops_chunks(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE corpora (corpus_id TEXT PRIMARY KEY, root_path TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE documents (
                doc_id TEXT PRIMARY KEY, corpus_id TEXT NOT NULL, source_path TEXT NOT NULL,
                status TEXT NOT NULL, current_revision_id TEXT, current_config_id TEXT, updated_at TEXT NOT NULL
            );
            CREATE TABLE revisions (
                doc_id TEXT NOT NULL, revision_id TEXT NOT NULL, content TEXT NOT NULL,
                byte_size INTEGER NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (doc_id, revision_id)
            );
            CREATE TABLE chunk_configs (config_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL);
            CREATE TABLE chunks (chunk_id TEXT PRIMARY KEY, doc_id TEXT NOT NULL);
            CREATE TABLE runs (run_id INTEGER PRIMARY KEY AUTOINCREMENT, corpus_id TEXT NOT NULL,
                config_id TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT NOT NULL, counts_json TEXT NOT NULL);
            CREATE TABLE run_files (run_id INTEGER NOT NULL, source_path TEXT NOT NULL,
                outcome TEXT NOT NULL, reason TEXT, PRIMARY KEY (run_id, source_path, outcome));
            INSERT INTO corpora VALUES ('c1', '/tmp/c1', '2026-01-01');
            INSERT INTO documents VALUES ('d1', 'c1', 'a.md', 'active', 'r1', 'cfg1', '2026-01-01');
            PRAGMA user_version = 1;
            """
        )

    conn = storage.connect(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == storage.SCHEMA_VERSION
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        assert "chunks" not in tables
        doc = storage.get_document(conn, "d1")
        assert doc is not None
        assert doc.current_revision_id is None
        assert doc.current_config_id is None
        assert doc.current_embedding_model is None
    finally:
        conn.close()


def test_rerun_adds_no_metadata_or_opensearch_duplicates_and_skips_embedding(write, db_path, fake_store, fake_embedder):
    write("doc.md", "# Title\n\nParagraph one.\n")

    first = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)
    counts_after_first = _table_counts(db_path)
    embed_calls_after_first = len(fake_embedder.calls)

    second = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)
    counts_after_second = _table_counts(db_path)

    assert first.counts["new"] == 1
    assert second.counts["unchanged"] == 1
    assert second.total_passages == first.total_passages
    assert len(fake_embedder.calls) == embed_calls_after_first
    for table in ("corpora", "documents", "revisions", "chunk_configs"):
        assert counts_after_second[table] == counts_after_first[table]
    assert counts_after_second["runs"] == counts_after_first["runs"] + 1


def test_changed_file_switches_current_revision_in_opensearch(write, db_path, fake_store, fake_embedder):
    write("doc.md", "# Title\n\nFirst version.\n")
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    conn = storage.connect(db_path)
    doc_row = storage.find_documents(conn, "doc.md")[0]
    first_rev = doc_row["current_revision_id"]
    conn.close()

    write("doc.md", "# Title\n\nSecond version with different text.\n")
    report = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert report.counts["updated"] == 1
    conn = storage.connect(db_path)
    try:
        doc_row = storage.find_documents(conn, "doc.md")[0]
        second_rev = doc_row["current_revision_id"]
        assert second_rev != first_rev
        assert doc_row["current_embedding_model"] == fake_embedder.model
        passages = fake_store.current_passages(doc_row["doc_id"])
        assert len(passages) == 1
        assert "Second version" in passages[0].text
        assert passages[0].revision_id == second_rev
        assert report.total_passages == 1
    finally:
        conn.close()


def test_fault_during_opensearch_upsert_preserves_previous_state(write, db_path, fake_store, fake_embedder, monkeypatch):
    write("doc.md", "# Title\n\nOriginal content.\n")
    ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    conn = storage.connect(db_path)
    before_doc = storage.find_documents(conn, "doc.md")[0]
    before_rev = before_doc["current_revision_id"]
    before_counts = _table_counts(db_path)
    conn.close()

    def broken_upsert(*args, **kwargs):
        raise RuntimeError("injected OpenSearch upsert failure")

    monkeypatch.setattr(fake_store, "upsert_revision_chunks", broken_upsert)

    write("doc.md", "# Title\n\nUpdated content that fails.\n")
    report = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert report.counts["failed"] == 1
    assert report.exit_code == 1
    after_counts = _table_counts(db_path)
    for table in ("documents", "revisions"):
        assert after_counts[table] == before_counts[table]

    conn = storage.connect(db_path)
    try:
        after_doc = storage.find_documents(conn, "doc.md")[0]
        assert after_doc["current_revision_id"] == before_rev
        passages = fake_store.current_passages(after_doc["doc_id"])
        assert len(passages) == 1
        assert "Original content." in passages[0].text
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


def test_reconfiguring_chunk_size_or_embedding_model_updates_passages(write, db_path, fake_store, fake_embedder):
    write("doc.md", "# Title\n\n" + ("word " * 120))
    first = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=None,
        config=ChunkConfig(chunk_size=1000, chunk_overlap=0),
    )
    second = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        config=ChunkConfig(chunk_size=1000, chunk_overlap=0),
    )
    third = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=FakeEmbedder(model="other-model:v2", dimension=4),
        config=ChunkConfig(chunk_size=200, chunk_overlap=20),
    )

    assert first.total_passages == 1
    assert second.counts["updated"] == 1
    assert third.counts["updated"] == 1
    assert third.total_passages > 1


def test_resolve_corpus_auto_single_disambiguates_multiple_and_rejects_unknown(
    tmp_path, db_path, fake_store, fake_embedder
):
    corpus_a = tmp_path / "corpus_a"
    corpus_b = tmp_path / "corpus_b"
    corpus_a.mkdir()
    corpus_b.mkdir()
    (corpus_a / "a.md").write_text("# A\n\nHello A.\n", encoding="utf-8")
    (corpus_b / "b.md").write_text("# B\n\nHello B.\n", encoding="utf-8")

    # Empty DB rejects auto-resolution.
    conn = storage.connect(db_path)
    try:
        with pytest.raises(storage.CorpusResolutionError, match="no corpora found"):
            storage.resolve_corpus(conn)
    finally:
        conn.close()

    # Single corpus auto-resolves.
    ingest_directory(corpus_a, db_path, chunk_store=fake_store, embedder=fake_embedder)
    conn = storage.connect(db_path)
    try:
        resolved = storage.resolve_corpus(conn)
        assert resolved.root_path == str(corpus_a.resolve())
        assert storage.corpus_embedding_models(conn, resolved.corpus_id) == [fake_embedder.model]
    finally:
        conn.close()

    # Multiple corpora require --root.
    ingest_directory(corpus_b, db_path, chunk_store=fake_store, embedder=None)
    conn = storage.connect(db_path)
    try:
        with pytest.raises(storage.CorpusResolutionError, match="multiple corpora exist"):
            storage.resolve_corpus(conn)

        resolved_b = storage.resolve_corpus(conn, corpus_b)
        assert resolved_b.root_path == str(corpus_b.resolve())
        assert storage.corpus_embedding_models(conn, resolved_b.corpus_id) == [None]

        with pytest.raises(storage.CorpusResolutionError, match="corpus not registered"):
            storage.resolve_corpus(conn, tmp_path / "unknown")
    finally:
        conn.close()


def test_v2_database_migrates_to_v3_preserving_active_documents_and_persists_parser(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE corpora (corpus_id TEXT PRIMARY KEY, root_path TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE documents (
                doc_id TEXT PRIMARY KEY, corpus_id TEXT NOT NULL, source_path TEXT NOT NULL,
                status TEXT NOT NULL, current_revision_id TEXT, current_config_id TEXT,
                current_embedding_model TEXT, updated_at TEXT NOT NULL
            );
            CREATE TABLE revisions (
                doc_id TEXT NOT NULL, revision_id TEXT NOT NULL, content TEXT NOT NULL,
                byte_size INTEGER NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (doc_id, revision_id)
            );
            CREATE TABLE chunk_configs (config_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL);
            CREATE TABLE runs (run_id INTEGER PRIMARY KEY AUTOINCREMENT, corpus_id TEXT NOT NULL,
                config_id TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT NOT NULL, counts_json TEXT NOT NULL);
            CREATE TABLE run_files (run_id INTEGER NOT NULL, source_path TEXT NOT NULL,
                outcome TEXT NOT NULL, reason TEXT, PRIMARY KEY (run_id, source_path, outcome));
            INSERT INTO corpora VALUES ('c1', '/tmp/c1', '2026-01-01');
            INSERT INTO documents VALUES ('d1', 'c1', 'a.md', 'active', 'r1', 'cfg1', 'm1', '2026-01-01');
            PRAGMA user_version = 2;
            """
        )

    conn = storage.connect(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == storage.SCHEMA_VERSION
        doc = storage.get_document(conn, "d1")
        assert doc is not None
        assert doc.current_revision_id == "r1"
        assert doc.current_config_id == "cfg1"
        assert doc.current_embedding_model == "m1"
        assert doc.source_sha256 is None
        assert doc.parser is None

        storage.store_revision(
            conn,
            corpus="c1",
            document="d2",
            source_path="spec.pdf",
            revision="r2",
            content="# Spec",
            byte_size=123,
            config=ChunkConfig(),
            embedding_model="m1",
            source_sha256="abc123",
            parser="docling:ocr=0,lang=-,table=1",
        )
        doc2 = storage.get_document(conn, "d2")
        assert doc2 is not None
        assert doc2.source_sha256 == "abc123"
        assert doc2.parser == "docling:ocr=0,lang=-,table=1"
    finally:
        conn.close()


def test_list_corpora_list_documents_pagination_and_resolve_by_id(
    tmp_path, db_path, fake_store, fake_embedder
):
    c1 = tmp_path / "c1"
    c2 = tmp_path / "c2"
    c1.mkdir()
    c2.mkdir()
    (c1 / "a.md").write_text("# A\n\nAlpha.\n", encoding="utf-8")
    (c1 / "b.md").write_text("# B\n\nBeta.\n", encoding="utf-8")
    (c2 / "c.md").write_text("# C\n\nGamma.\n", encoding="utf-8")

    ingest_directory(c1, db_path, chunk_store=fake_store, embedder=fake_embedder)
    ingest_directory(c2, db_path, chunk_store=fake_store, embedder=None)

    conn = storage.connect(db_path)
    try:
        corpora = storage.list_corpora(conn)
        assert len(corpora) == 2
        assert corpora[0].active_documents == 2
        assert corpora[0].embedding_models == (fake_embedder.model,)
        assert corpora[1].active_documents == 1
        assert corpora[1].embedding_models == ()

        resolved = storage.resolve_corpus_by_id(conn, corpora[0].corpus_id)
        assert resolved.root_path == str(c1.resolve())
        with pytest.raises(storage.CorpusResolutionError, match="corpus not found"):
            storage.resolve_corpus_by_id(conn, "unknown-id")

        total, page1 = storage.list_documents(conn, corpus_id=corpora[0].corpus_id, limit=1, offset=0)
        assert total == 2
        assert len(page1) == 1
        assert page1[0].source_path == "a.md"

        total2, page2 = storage.list_documents(conn, corpus_id=corpora[0].corpus_id, limit=1, offset=1)
        assert total2 == 2
        assert len(page2) == 1
        assert page2[0].source_path == "b.md"
    finally:
        conn.close()


def test_v3_database_migrates_to_v4_preserving_revisions_and_supporting_external_id(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE corpora (corpus_id TEXT PRIMARY KEY, root_path TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
            CREATE TABLE documents (
                doc_id TEXT PRIMARY KEY, corpus_id TEXT NOT NULL REFERENCES corpora(corpus_id),
                source_path TEXT NOT NULL, status TEXT NOT NULL, current_revision_id TEXT,
                current_config_id TEXT, current_embedding_model TEXT, source_sha256 TEXT,
                parser TEXT, updated_at TEXT NOT NULL, UNIQUE (corpus_id, source_path)
            );
            CREATE TABLE revisions (
                doc_id TEXT NOT NULL REFERENCES documents(doc_id),
                revision_id TEXT NOT NULL, content TEXT NOT NULL,
                byte_size INTEGER NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (doc_id, revision_id)
            );
            CREATE TABLE chunk_configs (config_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL);
            CREATE TABLE runs (run_id INTEGER PRIMARY KEY AUTOINCREMENT, corpus_id TEXT NOT NULL,
                config_id TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT NOT NULL, counts_json TEXT NOT NULL);
            CREATE TABLE run_files (run_id INTEGER NOT NULL, source_path TEXT NOT NULL,
                outcome TEXT NOT NULL, reason TEXT, PRIMARY KEY (run_id, source_path, outcome));
            INSERT INTO corpora VALUES ('c1', '/tmp/c1', '2026-01-01');
            INSERT INTO documents VALUES ('d1', 'c1', 'a.md', 'active', 'r1', 'cfg1', 'm1', 'sha1', 'plain_text', '2026-01-01');
            INSERT INTO revisions VALUES ('d1', 'r1', '# A', 3, '2026-01-01');
            PRAGMA user_version = 3;
            """
        )

    conn = storage.connect(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
        doc1 = storage.get_document(conn, "d1")
        assert doc1 is not None
        assert doc1.source_path == "a.md"
        assert doc1.external_id is None
        assert storage.revision_content(conn, "d1", "r1") == "# A"

        # Two Drive files in the same folder with identical display names and distinct external_id values.
        gdrive_root = "gdrive://folder_123"
        gdrive_corpus = storage.ids.corpus_id(gdrive_root)
        storage.ensure_corpus(conn, gdrive_corpus, gdrive_root)
        storage.store_revision(
            conn,
            corpus=gdrive_corpus,
            document=storage.ids.doc_id(gdrive_corpus, "gdrive:fileA"),
            source_path="Report.pdf",
            revision="revA",
            content="Alpha",
            byte_size=5,
            config=ChunkConfig(),
            external_id="fileA",
        )
        storage.store_revision(
            conn,
            corpus=gdrive_corpus,
            document=storage.ids.doc_id(gdrive_corpus, "gdrive:fileB"),
            source_path="Report.pdf",
            revision="revB",
            content="Beta",
            byte_size=4,
            config=ChunkConfig(),
            external_id="fileB",
        )

        # Renaming fileA updates source_path in place for the same doc_id and external_id.
        doc_a_id = storage.ids.doc_id(gdrive_corpus, "gdrive:fileA")
        storage.store_revision(
            conn,
            corpus=gdrive_corpus,
            document=doc_a_id,
            source_path="Sub/RenamedReport.pdf",
            revision="revA",
            content="Alpha",
            byte_size=5,
            config=ChunkConfig(),
            external_id="fileA",
        )
        doc_a = storage.get_document(conn, doc_a_id)
        assert doc_a is not None
        assert doc_a.source_path == "Sub/RenamedReport.pdf"
        assert doc_a.external_id == "fileA"

        resolved = storage.resolve_corpus(conn, "gdrive://folder_123")
        assert resolved.corpus_id == gdrive_corpus
        assert resolved.root_path == gdrive_root
        # Also handle Path("gdrive://folder_123") collapsing "//" to "/".
        resolved_from_path = storage.resolve_corpus(conn, storage.Path("gdrive://folder_123"))
        assert resolved_from_path.corpus_id == gdrive_corpus
    finally:
        conn.close()
