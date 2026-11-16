"""Ingest supported local documents into OpenSearch + SQLite metadata."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rag import ids, storage
from rag.chunking import ChunkConfig, split_extracted_document
from rag.config import DoclingConfig
from rag.discovery import discover, is_plain_text
from rag.docling_client import DoclingServeClient, ExtractedPage
from rag.embeddings import Embedder
from rag.extractors import PLAIN_TEXT_PARSER_KEY, DoclingConverter, sha256_hex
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
    docling_client: DoclingConverter | None = None,
    docling_config: DoclingConfig | None = None,
    include_images: bool | None = None,
) -> RunReport:
    """Scan ``root``, extract/embed passages, and persist chunks in OpenSearch and SQLite."""
    config = config or ChunkConfig()
    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    resolved_docling_cfg = docling_config or DoclingConfig()
    resolved_include_images = (
        include_images if include_images is not None else resolved_docling_cfg.include_images
    )

    embedding_model = embedder.model if embedder is not None else None
    if embedder is not None and embedder.dimension is not None:
        chunk_store.ensure_index(embedding_model=embedding_model, dimension=embedder.dimension)
    else:
        chunk_store.ensure_index()

    discovery = discover(root, include_images=resolved_include_images)
    conn = storage.connect(db_path)
    owned_docling_client: DoclingServeClient | None = None

    def get_docling_client() -> DoclingConverter:
        nonlocal owned_docling_client
        if docling_client is not None:
            return docling_client
        if owned_docling_client is None:
            owned_docling_client = DoclingServeClient(resolved_docling_cfg)
        return owned_docling_client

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
                    get_docling_client=get_docling_client,
                    default_docling_parser_key=(
                        docling_client.parser_key
                        if docling_client is not None
                        else resolved_docling_cfg.parser_key
                    ),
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
        if owned_docling_client is not None:
            owned_docling_client.close()
        conn.close()


def _ingest_file(
    conn,
    *,
    chunk_store: ChunkStore,
    embedder: Embedder | None,
    get_docling_client,
    default_docling_parser_key: str,
    corpus: str,
    document: str,
    path: Path,
    source_path: str,
    config: ChunkConfig,
    max_bytes: int,
) -> FileResult:
    try:
        data = read_limited(path, max_bytes)
    except RejectedInput as exc:
        return FileResult(source_path, "rejected", str(exc))
    except OSError as exc:
        return FileResult(source_path, "rejected", f"unreadable: {exc.strerror or type(exc).__name__}")

    source_sha256 = sha256_hex(data)
    embedding_model = embedder.model if embedder is not None else None
    state = storage.get_document(conn, document)

    pages: tuple[ExtractedPage, ...]
    if is_plain_text(path):
        try:
            text = normalize_bytes(data, max_bytes)
        except RejectedInput as exc:
            return FileResult(source_path, "rejected", str(exc))
        parser_key = PLAIN_TEXT_PARSER_KEY
        revision = ids.revision_id(text)
        if (
            state is not None
            and state.status == "active"
            and state.current_revision_id == revision
            and state.current_config_id == config.config_id
            and state.current_embedding_model == embedding_model
            and state.parser in (None, PLAIN_TEXT_PARSER_KEY)
        ):
            return FileResult(source_path, "unchanged")
        pages = (ExtractedPage(page_no=None, text=text),)
    else:
        parser_key = default_docling_parser_key
        if (
            state is not None
            and state.status == "active"
            and state.source_sha256 == source_sha256
            and state.parser == parser_key
            and state.current_config_id == config.config_id
            and state.current_embedding_model == embedding_model
        ):
            return FileResult(source_path, "unchanged")
        try:
            converted = get_docling_client().convert_bytes(path.name, data)
        except RejectedInput as exc:
            return FileResult(source_path, "rejected", str(exc))
        except Exception as exc:
            return FileResult(source_path, "failed", f"{type(exc).__name__}: {exc}")
        text = converted.full_text
        pages = converted.pages
        parser_key = converted.parser_key
        revision = ids.revision_id(text)

    outcome = "new" if state is None or state.status == "removed" else "updated"
    was_current_revision = (
        state is not None
        and state.status == "active"
        and state.current_revision_id == revision
        and state.current_config_id == config.config_id
    )
    try:
        _, passages = split_extracted_document(
            [(p.page_no, p.text) for p in pages],
            config,
            parser=parser_key,
        )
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
            source_sha256=source_sha256,
            parser=parser_key,
        )
    except Exception as exc:  # isolate the failure to this file
        return FileResult(source_path, "failed", f"{type(exc).__name__}: {exc}")
    return FileResult(source_path, outcome, passages=len(passages))
