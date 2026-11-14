"""Command-line interface: ``rag ingest`` and ``rag show``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rag import storage
from rag.chunking import DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, ChunkConfig
from rag.config import ConfigError, EmbeddingConfig, OpenSearchConfig, load_env
from rag.embeddings import OpenAICompatibleEmbedder
from rag.ingest import ingest_directory
from rag.normalize import DEFAULT_MAX_BYTES
from rag.opensearch_store import OpenSearchChunkStore, OpenSearchStoreError, create_client

DEFAULT_DB = Path("data/rag.sqlite3")
EXIT_OK, EXIT_PARTIAL, EXIT_USAGE = 0, 1, 2


def _positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or a positive integer")
    return number


def _add_opensearch_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--opensearch-url",
        default=None,
        help="OpenSearch HTTPS/HTTP URL (defaults to OPENSEARCH_URL or https://localhost:9200)",
    )
    parser.add_argument(
        "--opensearch-index",
        default=None,
        help="OpenSearch chunk index name (defaults to OPENSEARCH_INDEX_NAME or rag_chunks)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rag", description="Markdown ingestion with OpenSearch chunks and embeddings.")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="read Markdown files, embed passages, and store them in OpenSearch")
    ingest.add_argument("directory", type=Path, help="directory to scan recursively")
    ingest.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    ingest.add_argument(
        "--chunk-size",
        type=_positive_int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"maximum passage length in characters (default: {DEFAULT_CHUNK_SIZE})",
    )
    ingest.add_argument(
        "--chunk-overlap",
        type=_non_negative_int,
        default=DEFAULT_CHUNK_OVERLAP,
        help=f"overlap between passages in characters (default: {DEFAULT_CHUNK_OVERLAP})",
    )
    ingest.add_argument(
        "--max-bytes",
        type=_positive_int,
        default=DEFAULT_MAX_BYTES,
        help=f"maximum file size in bytes (default: {DEFAULT_MAX_BYTES})",
    )
    _add_opensearch_args(ingest)
    ingest.add_argument(
        "--embedding-url",
        default=None,
        help="OpenAI-compatible /v1 base URL (defaults to RAG_EMBEDDING_BASE_URL)",
    )
    ingest.add_argument(
        "--embedding-model",
        default=None,
        help="Embedding model ID (defaults to RAG_EMBEDDING_MODEL or qwen3-embedding:4b-q8_0)",
    )
    ingest.add_argument(
        "--embedding-batch-size",
        type=_positive_int,
        default=None,
        help="Passages per embedding request (defaults to RAG_EMBEDDING_BATCH_SIZE or 64)",
    )
    ingest.add_argument(
        "--no-embed",
        action="store_true",
        help="Store chunks in OpenSearch without calling the embedding API",
    )

    show = sub.add_parser("show", help="list the current passages of an ingested file from OpenSearch")
    show.add_argument("source_path", help="file path relative to the ingested directory")
    show.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    show.add_argument("--root", type=Path, help="ingested directory, required if the path exists in several corpora")
    _add_opensearch_args(show)
    return parser


def _build_chunk_store(args: argparse.Namespace) -> OpenSearchChunkStore:
    os_config = OpenSearchConfig.from_env(url=args.opensearch_url, index_name=args.opensearch_index)
    client = create_client(os_config)
    store = OpenSearchChunkStore(
        client,
        index_name=os_config.index_name,
        number_of_shards=os_config.number_of_shards,
        number_of_replicas=os_config.number_of_replicas,
    )
    store.ping()
    return store


def _cmd_ingest(args: argparse.Namespace) -> int:
    if not args.directory.is_dir():
        print(f"error: not a directory: {args.directory}", file=sys.stderr)
        return EXIT_USAGE
    try:
        config = ChunkConfig(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    chunk_store = _build_chunk_store(args)
    embedder = None
    if not args.no_embed:
        emb_config = EmbeddingConfig.from_env(
            base_url=args.embedding_url,
            model=args.embedding_model,
            batch_size=args.embedding_batch_size,
        )
        embedder = OpenAICompatibleEmbedder(emb_config)

    try:
        report = ingest_directory(
            args.directory,
            args.db,
            chunk_store=chunk_store,
            embedder=embedder,
            config=config,
            max_bytes=args.max_bytes,
        )
    finally:
        if embedder is not None:
            embedder.close()

    counts = report.counts
    print(f"Ingested {report.root} (run {report.run_id})")
    print("  " + "  ".join(f"{name}: {count}" for name, count in counts.items()))
    print(f"  current passages: {report.total_passages}")
    for outcome, title in (("rejected", "Rejected"), ("failed", "Failed"),
                           ("skipped", "Skipped"), ("removed", "Removed")):
        items = report.by_outcome(outcome)
        if items:
            print(f"{title}:")
            for item in items:
                suffix = f": {item.reason}" if item.reason else ""
                print(f"  {item.source_path}{suffix}")
    return report.exit_code


def _cmd_show(args: argparse.Namespace) -> int:
    if not args.db.is_file():
        print(f"error: database not found: {args.db}", file=sys.stderr)
        return EXIT_USAGE

    chunk_store = _build_chunk_store(args)
    conn = storage.connect(args.db)
    try:
        matches = storage.find_documents(conn, args.source_path)
        if args.root is not None:
            root = str(args.root.resolve())
            matches = [m for m in matches if m["root_path"] == root]
        if not matches:
            print(f"error: no active document for {args.source_path}", file=sys.stderr)
            return EXIT_USAGE
        if len(matches) > 1:
            roots = ", ".join(m["root_path"] for m in matches)
            print(f"error: {args.source_path} exists in several corpora ({roots}); use --root", file=sys.stderr)
            return EXIT_USAGE

        document = matches[0]
        passages = chunk_store.current_passages(document["doc_id"])
        emb_label = document["current_embedding_model"] or "none"
        print(f"{document['source_path']}  (root {document['root_path']})")
        print(
            f"  revision {document['current_revision_id']}  config {document['current_config_id']}"
            f"  embedding {emb_label}  passages: {len(passages)}"
        )
        for chunk in passages:
            heading = " > ".join(chunk.heading_path) or "-"
            print()
            print(
                f"--- #{chunk.ordinal}  chars {chunk.start_char}-{chunk.end_char}"
                f"  lines {chunk.start_line}-{chunk.end_line}  headings: {heading}"
            )
            print(chunk.text)
        return EXIT_OK
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    load_env()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "ingest":
            return _cmd_ingest(args)
        return _cmd_show(args)
    except (storage.SchemaError, ConfigError, OpenSearchStoreError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
