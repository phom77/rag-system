"""Ingest every Markdown file of a local directory into passages."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rag import ids, storage
from rag.chunking import ChunkConfig, split_markdown
from rag.discovery import discover
from rag.normalize import DEFAULT_MAX_BYTES, RejectedInput, normalize_bytes, read_limited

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
    config: ChunkConfig | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> RunReport:
    """Scan ``root`` and store passages of every accepted Markdown file.

    ``root`` must be an existing directory. Each file is processed in its own
    transaction, so a failure leaves that file's previous state intact.
    """
    config = config or ChunkConfig()
    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))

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
            results.append(_ingest_file(conn, corpus, document, path, source_path, config, max_bytes))

        results.extend(FileResult(p, "skipped", reason) for p, reason in discovery.skipped)
        results.extend(FileResult(p, "failed", reason) for p, reason in discovery.errors)
        if discovery.complete:
            results.extend(FileResult(p, "removed") for p in storage.mark_removed(conn, corpus, seen))

        report = RunReport(root=root, run_id=0, results=results)
        report.total_passages = storage.count_current_passages(conn, corpus)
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

    revision = ids.revision_id(text)
    state = storage.get_document(conn, document)
    if (
        state is not None
        and state.status == "active"
        and state.current_revision_id == revision
        and state.current_config_id == config.config_id
    ):
        return FileResult(source_path, "unchanged")

    outcome = "new" if state is None or state.status == "removed" else "updated"
    try:
        passages = split_markdown(text, config)
        storage.store_revision(
            conn,
            corpus=corpus,
            document=document,
            source_path=source_path,
            revision=revision,
            content=text,
            byte_size=len(data),
            config=config,
            passages=passages,
        )
    except Exception as exc:  # isolate the failure to this file
        return FileResult(source_path, "failed", f"{type(exc).__name__}: {exc}")
    return FileResult(source_path, outcome, passages=len(passages))
