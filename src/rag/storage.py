"""SQLite persistence for documents, revisions, passages, and runs."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from rag import ids
from rag.chunking import ChunkConfig, Passage

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE corpora (
    corpus_id   TEXT PRIMARY KEY,
    root_path   TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL
);

CREATE TABLE documents (
    doc_id              TEXT PRIMARY KEY,
    corpus_id           TEXT NOT NULL REFERENCES corpora(corpus_id),
    source_path         TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('active', 'removed')),
    current_revision_id TEXT,
    current_config_id   TEXT,
    updated_at          TEXT NOT NULL,
    UNIQUE (corpus_id, source_path)
);

CREATE TABLE revisions (
    doc_id      TEXT NOT NULL REFERENCES documents(doc_id),
    revision_id TEXT NOT NULL,
    content     TEXT NOT NULL,
    byte_size   INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (doc_id, revision_id)
);

CREATE TABLE chunk_configs (
    config_id     TEXT PRIMARY KEY,
    settings_json TEXT NOT NULL
);

CREATE TABLE chunks (
    chunk_id          TEXT PRIMARY KEY,
    doc_id            TEXT NOT NULL,
    revision_id       TEXT NOT NULL,
    config_id         TEXT NOT NULL REFERENCES chunk_configs(config_id),
    ordinal           INTEGER NOT NULL,
    text              TEXT NOT NULL,
    start_char        INTEGER NOT NULL,
    end_char          INTEGER NOT NULL,
    start_line        INTEGER NOT NULL,
    end_line          INTEGER NOT NULL,
    heading_path_json TEXT NOT NULL,
    FOREIGN KEY (doc_id, revision_id) REFERENCES revisions(doc_id, revision_id),
    UNIQUE (doc_id, revision_id, config_id, ordinal)
);

CREATE TABLE runs (
    run_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    corpus_id   TEXT NOT NULL REFERENCES corpora(corpus_id),
    config_id   TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    counts_json TEXT NOT NULL
);

CREATE TABLE run_files (
    run_id      INTEGER NOT NULL REFERENCES runs(run_id),
    source_path TEXT NOT NULL,
    outcome     TEXT NOT NULL,
    reason      TEXT,
    PRIMARY KEY (run_id, source_path, outcome)
);
"""


class SchemaError(Exception):
    """Raised when the database was created by an unknown schema version."""


@dataclass(frozen=True)
class DocumentState:
    doc_id: str
    status: str
    current_revision_id: str | None
    current_config_id: str | None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the database, creating the schema on first use."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        _ensure_schema(conn)
    except Exception:
        conn.close()
        raise
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current == SCHEMA_VERSION:
        return
    has_tables = conn.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
    if current != 0 or has_tables:
        raise SchemaError(
            f"database schema version {current} is not supported (expected {SCHEMA_VERSION})"
        )
    conn.execute("BEGIN IMMEDIATE")
    try:
        for statement in _SCHEMA.split(";"):
            if statement.strip():
                conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def ensure_corpus(conn: sqlite3.Connection, corpus: str, root_path: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO corpora (corpus_id, root_path, created_at) VALUES (?, ?, ?)",
        (corpus, root_path, utc_now()),
    )


def get_document(conn: sqlite3.Connection, document: str) -> DocumentState | None:
    row = conn.execute(
        "SELECT doc_id, status, current_revision_id, current_config_id FROM documents WHERE doc_id = ?",
        (document,),
    ).fetchone()
    return DocumentState(**dict(row)) if row else None


def _insert_chunks(
    conn: sqlite3.Connection,
    document: str,
    revision: str,
    config: ChunkConfig,
    passages: Sequence[Passage],
) -> None:
    conn.executemany(
        """
        INSERT OR IGNORE INTO chunks (
            chunk_id, doc_id, revision_id, config_id, ordinal, text,
            start_char, end_char, start_line, end_line, heading_path_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                ids.chunk_id(document, revision, config.config_id, p.ordinal),
                document,
                revision,
                config.config_id,
                p.ordinal,
                p.text,
                p.start_char,
                p.end_char,
                p.start_line,
                p.end_line,
                json.dumps(list(p.heading_path), ensure_ascii=False),
            )
            for p in passages
        ],
    )


def store_revision(
    conn: sqlite3.Connection,
    *,
    corpus: str,
    document: str,
    source_path: str,
    revision: str,
    content: str,
    byte_size: int,
    config: ChunkConfig,
    passages: Sequence[Passage],
) -> None:
    """Store a revision and its passages and make it current, atomically."""
    now = utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """
            INSERT INTO documents (doc_id, corpus_id, source_path, status, updated_at)
            VALUES (?, ?, ?, 'active', ?)
            ON CONFLICT (doc_id) DO NOTHING
            """,
            (document, corpus, source_path, now),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO revisions (doc_id, revision_id, content, byte_size, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (document, revision, content, byte_size, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO chunk_configs (config_id, settings_json) VALUES (?, ?)",
            (config.config_id, config.settings_json),
        )
        _insert_chunks(conn, document, revision, config, passages)
        conn.execute(
            """
            UPDATE documents
            SET status = 'active', current_revision_id = ?, current_config_id = ?, updated_at = ?
            WHERE doc_id = ?
            """,
            (revision, config.config_id, now, document),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def mark_removed(conn: sqlite3.Connection, corpus: str, seen: Iterable[str]) -> list[str]:
    """Mark active documents of ``corpus`` not in ``seen`` as removed."""
    seen_set = set(seen)
    rows = conn.execute(
        "SELECT doc_id, source_path FROM documents WHERE corpus_id = ? AND status = 'active'",
        (corpus,),
    ).fetchall()
    missing = [(row["doc_id"], row["source_path"]) for row in rows if row["doc_id"] not in seen_set]
    if not missing:
        return []
    now = utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.executemany(
            """
            UPDATE documents
            SET status = 'removed', current_revision_id = NULL, current_config_id = NULL, updated_at = ?
            WHERE doc_id = ?
            """,
            [(now, document) for document, _ in missing],
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return sorted(path for _, path in missing)


_CURRENT_CHUNKS = """
    SELECT c.* FROM chunks AS c
    JOIN documents AS d
      ON d.doc_id = c.doc_id
     AND d.current_revision_id = c.revision_id
     AND d.current_config_id = c.config_id
    WHERE d.status = 'active'
"""


def count_current_passages(conn: sqlite3.Connection, corpus: str) -> int:
    return conn.execute(
        f"SELECT count(*) FROM ({_CURRENT_CHUNKS} AND d.corpus_id = ?)", (corpus,)
    ).fetchone()[0]


def find_documents(conn: sqlite3.Connection, source_path: str) -> list[sqlite3.Row]:
    """Return active documents with the given relative path, across corpora."""
    return conn.execute(
        """
        SELECT d.*, k.root_path FROM documents AS d
        JOIN corpora AS k ON k.corpus_id = d.corpus_id
        WHERE d.source_path = ? AND d.status = 'active'
        ORDER BY k.root_path
        """,
        (source_path,),
    ).fetchall()


def current_passages(conn: sqlite3.Connection, document: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"{_CURRENT_CHUNKS} AND d.doc_id = ? ORDER BY c.ordinal", (document,)
    ).fetchall()


def revision_content(conn: sqlite3.Connection, document: str, revision: str) -> str:
    return conn.execute(
        "SELECT content FROM revisions WHERE doc_id = ? AND revision_id = ?", (document, revision)
    ).fetchone()[0]


def record_run(
    conn: sqlite3.Connection,
    *,
    corpus: str,
    config: ChunkConfig,
    started_at: str,
    counts: dict[str, int],
    files: Iterable[tuple[str, str, str | None]],
) -> int:
    """Persist a run summary and per-file outcomes. Returns the run ID."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        cursor = conn.execute(
            """
            INSERT INTO runs (corpus_id, config_id, started_at, finished_at, counts_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (corpus, config.config_id, started_at, utc_now(), json.dumps(counts, sort_keys=True)),
        )
        run_id = cursor.lastrowid
        conn.executemany(
            "INSERT OR IGNORE INTO run_files (run_id, source_path, outcome, reason) VALUES (?, ?, ?, ?)",
            [(run_id, path, outcome, reason) for path, outcome, reason in files],
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return int(run_id)
