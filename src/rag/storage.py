"""SQLite metadata persistence for corpora, documents, revisions, configs, and runs."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from rag import ids
from rag.chunking import ChunkConfig

SCHEMA_VERSION = 4

_SCHEMA = """
CREATE TABLE corpora (
    corpus_id   TEXT PRIMARY KEY,
    root_path   TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL
);

CREATE TABLE documents (
    doc_id                  TEXT PRIMARY KEY,
    corpus_id               TEXT NOT NULL REFERENCES corpora(corpus_id),
    source_path             TEXT NOT NULL,
    external_id             TEXT,
    status                  TEXT NOT NULL CHECK (status IN ('active', 'removed')),
    current_revision_id     TEXT,
    current_config_id       TEXT,
    current_embedding_model TEXT,
    source_sha256           TEXT,
    parser                  TEXT,
    updated_at              TEXT NOT NULL
);

CREATE INDEX idx_documents_corpus_source_path
    ON documents(corpus_id, source_path);

CREATE UNIQUE INDEX idx_documents_corpus_external_id
    ON documents(corpus_id, external_id);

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


class CorpusResolutionError(Exception):
    """Raised when the requested corpus scope cannot be uniquely established."""


@dataclass(frozen=True)
class CorpusRecord:
    """Registered corpus metadata."""

    corpus_id: str
    root_path: str
    created_at: str


@dataclass(frozen=True)
class CorpusSummary:
    """Corpus listing summary including active document count and embedding models."""

    corpus_id: str
    root_path: str
    created_at: str
    active_documents: int
    embedding_models: tuple[str, ...]


@dataclass(frozen=True)
class DocumentState:
    doc_id: str
    status: str
    current_revision_id: str | None
    current_config_id: str | None
    current_embedding_model: str | None
    source_sha256: str | None = None
    parser: str | None = None
    source_path: str = ""
    external_id: str | None = None


@dataclass(frozen=True)
class DocumentRecord:
    """Detailed document listing row joined with corpus root path."""

    doc_id: str
    corpus_id: str
    root_path: str
    source_path: str
    status: str
    current_revision_id: str | None
    current_config_id: str | None
    current_embedding_model: str | None
    source_sha256: str | None
    parser: str | None
    updated_at: str
    external_id: str | None = None


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the database, creating or migrating the metadata schema on first use."""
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
    if current == 1:
        _migrate_v1_to_v2(conn)
        _migrate_v2_to_v3(conn)
        _migrate_v3_to_v4(conn)
        return
    if current == 2:
        _migrate_v2_to_v3(conn)
        _migrate_v3_to_v4(conn)
        return
    if current == 3:
        _migrate_v3_to_v4(conn)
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


def _migrate_v1_to_v2(conn: sqlite3.Connection) -> None:
    """Upgrade a v1 SQLite database by moving chunk storage to OpenSearch."""
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(documents)").fetchall()}
    conn.execute("BEGIN IMMEDIATE")
    try:
        if "current_embedding_model" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN current_embedding_model TEXT")
        # Force the next ingestion run to populate OpenSearch for previously active docs.
        conn.execute(
            """
            UPDATE documents
            SET current_revision_id = NULL,
                current_config_id = NULL,
                current_embedding_model = NULL
            WHERE status = 'active'
            """
        )
        conn.execute("DROP TABLE IF EXISTS chunks")
        conn.execute("PRAGMA user_version = 2")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _migrate_v2_to_v3(conn: sqlite3.Connection) -> None:
    """Upgrade a v2 SQLite database to track source file SHA-256 and parser key."""
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(documents)").fetchall()}
    conn.execute("BEGIN IMMEDIATE")
    try:
        if "source_sha256" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN source_sha256 TEXT")
        if "parser" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN parser TEXT")
        conn.execute("PRAGMA user_version = 3")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _migrate_v3_to_v4(conn: sqlite3.Connection) -> None:
    """Upgrade a v3 SQLite database to add ``external_id`` and relax path uniqueness."""
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """
                CREATE TABLE documents_new (
                    doc_id                  TEXT PRIMARY KEY,
                    corpus_id               TEXT NOT NULL REFERENCES corpora(corpus_id),
                    source_path             TEXT NOT NULL,
                    external_id             TEXT,
                    status                  TEXT NOT NULL CHECK (status IN ('active', 'removed')),
                    current_revision_id     TEXT,
                    current_config_id       TEXT,
                    current_embedding_model TEXT,
                    source_sha256           TEXT,
                    parser                  TEXT,
                    updated_at              TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO documents_new (
                    doc_id, corpus_id, source_path, external_id, status,
                    current_revision_id, current_config_id, current_embedding_model,
                    source_sha256, parser, updated_at
                )
                SELECT
                    doc_id, corpus_id, source_path, NULL, status,
                    current_revision_id, current_config_id, current_embedding_model,
                    source_sha256, parser, updated_at
                FROM documents
                """
            )
            conn.execute("DROP TABLE documents")
            conn.execute("ALTER TABLE documents_new RENAME TO documents")
            conn.execute(
                "CREATE INDEX idx_documents_corpus_source_path ON documents(corpus_id, source_path)"
            )
            conn.execute(
                "CREATE UNIQUE INDEX idx_documents_corpus_external_id ON documents(corpus_id, external_id)"
            )
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def normalize_root_key(root_path: Path | str) -> str:
    """Normalize a local directory path or virtual corpus URI (such as ``gdrive://<id>``)."""
    raw = str(root_path).strip()
    if raw.startswith("gdrive://"):
        folder_id = raw[len("gdrive://") :].strip("/")
        return f"gdrive://{folder_id}"
    if raw.startswith("gdrive:/"):
        folder_id = raw[len("gdrive:/") :].strip("/")
        return f"gdrive://{folder_id}"
    return str(Path(root_path).resolve())


def ensure_corpus(conn: sqlite3.Connection, corpus: str, root_path: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO corpora (corpus_id, root_path, created_at) VALUES (?, ?, ?)",
        (corpus, root_path, utc_now()),
    )


def resolve_corpus(conn: sqlite3.Connection, root_path: Path | str | None = None) -> CorpusRecord:
    """Resolve the single target corpus from SQLite metadata before retrieval."""
    if root_path is not None:
        resolved_root = normalize_root_key(root_path)
        corpus_id_val = ids.corpus_id(resolved_root)
        row = conn.execute(
            "SELECT corpus_id, root_path, created_at FROM corpora WHERE corpus_id = ?",
            (corpus_id_val,),
        ).fetchone()
        if row is None:
            raise CorpusResolutionError(f"corpus not registered for root: {resolved_root}")
        return CorpusRecord(
            corpus_id=str(row["corpus_id"]),
            root_path=str(row["root_path"]),
            created_at=str(row["created_at"]),
        )

    rows = conn.execute(
        "SELECT corpus_id, root_path, created_at FROM corpora ORDER BY root_path"
    ).fetchall()
    if not rows:
        raise CorpusResolutionError("no corpora found in database; run 'rag ingest' first")
    if len(rows) > 1:
        roots = ", ".join(str(r["root_path"]) for r in rows)
        raise CorpusResolutionError(f"multiple corpora exist ({roots}); use --root")
    only = rows[0]
    return CorpusRecord(
        corpus_id=str(only["corpus_id"]),
        root_path=str(only["root_path"]),
        created_at=str(only["created_at"]),
    )


def corpus_embedding_models(conn: sqlite3.Connection, corpus_id: str) -> list[str | None]:
    """Return distinct ``current_embedding_model`` values across active docs of ``corpus_id``."""
    rows = conn.execute(
        """
        SELECT DISTINCT current_embedding_model
        FROM documents
        WHERE corpus_id = ? AND status = 'active'
        ORDER BY current_embedding_model
        """,
        (corpus_id,),
    ).fetchall()
    return [row["current_embedding_model"] for row in rows]


def resolve_corpus_by_id(conn: sqlite3.Connection, corpus_id: str) -> CorpusRecord:
    """Resolve a registered corpus by ``corpus_id``."""
    row = conn.execute(
        "SELECT corpus_id, root_path, created_at FROM corpora WHERE corpus_id = ?",
        (corpus_id,),
    ).fetchone()
    if row is None:
        raise CorpusResolutionError(f"corpus not found: {corpus_id}")
    return CorpusRecord(
        corpus_id=str(row["corpus_id"]),
        root_path=str(row["root_path"]),
        created_at=str(row["created_at"]),
    )


def list_corpora(conn: sqlite3.Connection) -> list[CorpusSummary]:
    """List registered corpora with active document counts and embedding models."""
    rows = conn.execute(
        """
        SELECT c.corpus_id, c.root_path, c.created_at,
               COUNT(CASE WHEN d.status = 'active' THEN 1 END) AS active_documents
        FROM corpora AS c
        LEFT JOIN documents AS d ON d.corpus_id = c.corpus_id
        GROUP BY c.corpus_id, c.root_path, c.created_at
        ORDER BY c.root_path
        """
    ).fetchall()
    summaries: list[CorpusSummary] = []
    for row in rows:
        cid = str(row["corpus_id"])
        models = tuple(m for m in corpus_embedding_models(conn, cid) if m is not None)
        summaries.append(
            CorpusSummary(
                corpus_id=cid,
                root_path=str(row["root_path"]),
                created_at=str(row["created_at"]),
                active_documents=int(row["active_documents"]),
                embedding_models=models,
            )
        )
    return summaries


def list_documents(
    conn: sqlite3.Connection,
    *,
    corpus_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[DocumentRecord]]:
    """Return ``(total_active, page_records)`` sorted deterministically by ``source_path``."""
    if limit < 1:
        raise ValueError("limit must be >= 1")
    if offset < 0:
        raise ValueError("offset must be >= 0")

    where = "WHERE d.status = 'active'"
    params: list[object] = []
    if corpus_id is not None:
        where += " AND d.corpus_id = ?"
        params.append(corpus_id)

    total = int(
        conn.execute(f"SELECT COUNT(*) FROM documents AS d {where}", params).fetchone()[0]
    )
    rows = conn.execute(
        f"""
        SELECT d.doc_id, d.corpus_id, c.root_path, d.source_path, d.status,
               d.current_revision_id, d.current_config_id, d.current_embedding_model,
               d.source_sha256, d.parser, d.updated_at, d.external_id
        FROM documents AS d
        JOIN corpora AS c ON c.corpus_id = d.corpus_id
        {where}
        ORDER BY d.source_path ASC, c.root_path ASC
        LIMIT ? OFFSET ?
        """,
        (*params, limit, offset),
    ).fetchall()
    records = [DocumentRecord(**dict(row)) for row in rows]
    return total, records


def get_document_record(conn: sqlite3.Connection, doc_id: str) -> DocumentRecord | None:
    """Return full document record joined with corpus root path, or None if absent."""
    row = conn.execute(
        """
        SELECT d.doc_id, d.corpus_id, c.root_path, d.source_path, d.status,
               d.current_revision_id, d.current_config_id, d.current_embedding_model,
               d.source_sha256, d.parser, d.updated_at, d.external_id
        FROM documents AS d
        JOIN corpora AS c ON c.corpus_id = d.corpus_id
        WHERE d.doc_id = ?
        """,
        (doc_id,),
    ).fetchone()
    return DocumentRecord(**dict(row)) if row else None


def get_document(conn: sqlite3.Connection, document: str) -> DocumentState | None:
    row = conn.execute(
        """
        SELECT doc_id, status, current_revision_id, current_config_id,
               current_embedding_model, source_sha256, parser, source_path, external_id
        FROM documents
        WHERE doc_id = ?
        """,
        (document,),
    ).fetchone()
    return DocumentState(**dict(row)) if row else None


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
    embedding_model: str | None = None,
    source_sha256: str | None = None,
    parser: str | None = None,
    external_id: str | None = None,
) -> None:
    """Store a document revision and update active pointers atomically."""
    now = utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """
            INSERT INTO documents (doc_id, corpus_id, source_path, external_id, status, updated_at)
            VALUES (?, ?, ?, ?, 'active', ?)
            ON CONFLICT (doc_id) DO NOTHING
            """,
            (document, corpus, source_path, external_id, now),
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
        conn.execute(
            """
            UPDATE documents
            SET source_path = ?,
                external_id = COALESCE(?, external_id),
                status = 'active',
                current_revision_id = ?,
                current_config_id = ?,
                current_embedding_model = ?,
                source_sha256 = ?,
                parser = ?,
                updated_at = ?
            WHERE doc_id = ?
            """,
            (
                source_path,
                external_id,
                revision,
                config.config_id,
                embedding_model,
                source_sha256,
                parser,
                now,
                document,
            ),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def find_missing_active(conn: sqlite3.Connection, corpus: str, seen: Iterable[str]) -> list[tuple[str, str]]:
    """Return ``(doc_id, source_path)`` pairs for active docs of ``corpus`` not in ``seen``."""
    seen_set = set(seen)
    rows = conn.execute(
        "SELECT doc_id, source_path FROM documents WHERE corpus_id = ? AND status = 'active'",
        (corpus,),
    ).fetchall()
    missing = [(row["doc_id"], row["source_path"]) for row in rows if row["doc_id"] not in seen_set]
    return sorted(missing, key=lambda pair: pair[1])


def apply_removed(conn: sqlite3.Connection, doc_ids: Iterable[str]) -> None:
    """Mark ``doc_ids`` as removed in SQLite."""
    ids_list = list(doc_ids)
    if not ids_list:
        return
    now = utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.executemany(
            """
            UPDATE documents
            SET status = 'removed',
                current_revision_id = NULL,
                current_config_id = NULL,
                current_embedding_model = NULL,
                source_sha256 = NULL,
                parser = NULL,
                updated_at = ?
            WHERE doc_id = ?
            """,
            [(now, document) for document in ids_list],
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def mark_removed(conn: sqlite3.Connection, corpus: str, seen: Iterable[str]) -> list[str]:
    """Mark active documents of ``corpus`` not in ``seen`` as removed."""
    missing = find_missing_active(conn, corpus, seen)
    if not missing:
        return []
    apply_removed(conn, [doc_id for doc_id, _ in missing])
    return [path for _, path in missing]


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
