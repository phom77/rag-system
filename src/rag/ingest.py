"""Ingest every Markdown file of a local directory into OpenSearch + SQLite metadata."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rag import ids, storage
from rag.chunking import ChunkConfig, split_markdown
from rag.discovery import discover
from rag.embeddings import Embedder
from rag.normalize import DEFAULT_MAX_BYTES, RejectedInput, normalize_bytes, read_limited
from rag.opensearch_store import ChunkStore

OUTCOMES = ("new", "updated", "unchanged", "rejected", "failed", "skipped", "removed")
_PROBLEM_OUTCOMES = frozenset({"rejected", "failed"})


@dataclass(frozen=True)
class FileResult:
    source_path: str
    outcome: str
    reason: str | None = None
    passages: int = 0


@dataclass
class RunReport:
    root: Path
    run_id: int
    results: list[FileResult] = field(default_factory=list)
    total_passages: int = 0

    @property
    def counts(self) -> dict[str, int]:
        counts = dict.fromkeys(OUTCOMES, 0)
        for result in self.results:
            counts[result.outcome] += 1
        return counts

    def by_outcome(self, outcome: str) -> list[FileResult]:
        return [r for r in self.results if r.outcome == outcome]

    @property
    def exit_code(self) -> int:
        return 1 if any(r.outcome in _PROBLEM_OUTCOMES for r in self.results) else 0


def ingest_directory(
    root: Path,
    db_path: Path,
    *,
    chunk_store: ChunkStore,
    embedder: Embedder | None = None,
    config: ChunkConfig | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> RunReport:
    """Scan ``root``, embed passages, and persist chunks in OpenSearch and metadata in SQLite."""
    config = config or ChunkConfig()
    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    embedding_model = embedder.model if embedder is not None else None
    if embedder is not None and embedder.dimension is not None:
        chunk_store.ensure_index(embedding_model=embedding_model, dimension=embedder.dimension)
    else:
        chunk_store.ensure_index()

    discovery = discover(root)
    conn = storage.connect(db_path)
    try:
        started_at = storage.utc_now()
        corpus = ids.corpus_id(str(root))
        storage.ensure_corpus(conn, corpus, str(root))

        results: list[FileResult] = []
        seen: set[str] = set()
        for path in discovery.files:
            source_path = discovery.relative(path)
            document = ids.doc_id(corpus, source_path)
            seen.add(document)
            results.append(
                _ingest_file(
                    conn,
                    chunk_store=chunk_store,
                    embedder=embedder,
                    corpus=corpus,
                    document=document,
                    path=path,
                    source_path=source_path,
                    config=config,
                    max_bytes=max_bytes,
                )
            )

        results.extend(FileResult(p, "skipped", reason) for p, reason in discovery.skipped)
        results.extend(FileResult(p, "failed", reason) for p, reason in discovery.errors)
        if discovery.complete:
            missing = storage.find_missing_active(conn, corpus, seen)
            if missing:
                chunk_store.mark_removed([doc_id for doc_id, _ in missing])
                storage.apply_removed(conn, [doc_id for doc_id, _ in missing])
                results.extend(FileResult(source_path, "removed") for _, source_path in missing)

        report = RunReport(root=root, run_id=0, results=results)
        report.total_passages = chunk_store.count_current_passages(corpus)
        report.run_id = storage.record_run(
            conn,
            corpus=corpus,
            config=config,
            started_at=started_at,
            counts=report.counts,
            files=[(r.source_path, r.outcome, r.reason) for r in results],
        )
        return report
    finally:
        conn.close()


def _ingest_file(
    conn,
    *,
    chunk_store: ChunkStore,
    embedder: Embedder | None,
    corpus: str,
    document: str,
    path: Path,
    source_path: str,
    config: ChunkConfig,
    max_bytes: int,
) -> FileResult:
    try:
        data = read_limited(path, max_bytes)
        text = normalize_bytes(data, max_bytes)
    except RejectedInput as exc:
        return FileResult(source_path, "rejected", str(exc))
    except OSError as exc:
        return FileResult(source_path, "rejected", f"unreadable: {exc.strerror or type(exc).__name__}")

    embedding_model = embedder.model if embedder is not None else None
    revision = ids.revision_id(text)
    state = storage.get_document(conn, document)
    if (
        state is not None
        and state.status == "active"
        and state.current_revision_id == revision
        and state.current_config_id == config.config_id
        and state.current_embedding_model == embedding_model
    ):
        return FileResult(source_path, "unchanged")

    outcome = "new" if state is None or state.status == "removed" else "updated"
    was_current_revision = (
        state is not None
        and state.status == "active"
        and state.current_revision_id == revision
        and state.current_config_id == config.config_id
    )
    try:
        passages = split_markdown(text, config)
        vectors = embedder.embed_texts([p.text for p in passages]) if embedder is not None else None
        if vectors is not None and vectors:
            chunk_store.ensure_index(embedding_model=embedding_model, dimension=len(vectors[0]))

        chunk_store.upsert_revision_chunks(
            corpus=corpus,
            document=document,
            source_path=source_path,
            revision=revision,
            config=config,
            passages=passages,
            embedding_model=embedding_model,
            embeddings=vectors,
            was_current_revision=was_current_revision,
        )
        storage.store_revision(
            conn,
            corpus=corpus,
            document=document,
            source_path=source_path,
            revision=revision,
            content=text,
            byte_size=len(data),
            config=config,
            embedding_model=embedding_model,
        )
    except Exception as exc:  # isolate the failure to this file
        return FileResult(source_path, "failed", f"{type(exc).__name__}: {exc}")
    return FileResult(source_path, outcome, passages=len(passages))
