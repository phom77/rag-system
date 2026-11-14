"""Command-line interface: ``rag ingest`` and ``rag show``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rag import storage
from rag.chunking import DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, ChunkConfig
from rag.ingest import ingest_directory
from rag.normalize import DEFAULT_MAX_BYTES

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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rag", description="Local document ingestion and chunking.")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="read every Markdown file in a directory and store its passages")
    ingest.add_argument("directory", type=Path, help="directory to scan recursively")
    ingest.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite database (default: {DEFAULT_DB})")
    ingest.add_argument("--chunk-size", type=_positive_int, default=DEFAULT_CHUNK_SIZE,
                        help=f"maximum passage length in characters (default: {DEFAULT_CHUNK_SIZE})")
    ingest.add_argument("--chunk-overlap", type=_non_negative_int, default=DEFAULT_CHUNK_OVERLAP,
                        help=f"overlap between passages in characters (default: {DEFAULT_CHUNK_OVERLAP})")
    ingest.add_argument("--max-bytes", type=_positive_int, default=DEFAULT_MAX_BYTES,
                        help=f"maximum file size in bytes (default: {DEFAULT_MAX_BYTES})")

    show = sub.add_parser("show", help="list the current passages of an ingested file")
    show.add_argument("source_path", help="file path relative to the ingested directory")
    show.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite database (default: {DEFAULT_DB})")
    show.add_argument("--root", type=Path, help="ingested directory, required if the path exists in several corpora")
    return parser


def _cmd_ingest(args: argparse.Namespace) -> int:
    if not args.directory.is_dir():
        print(f"error: not a directory: {args.directory}", file=sys.stderr)
        return EXIT_USAGE
    try:
        config = ChunkConfig(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    report = ingest_directory(args.directory, args.db, config=config, max_bytes=args.max_bytes)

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
        passages = storage.current_passages(conn, document["doc_id"])
        print(f"{document['source_path']}  (root {document['root_path']})")
        print(f"  revision {document['current_revision_id']}  config {document['current_config_id']}"
              f"  passages: {len(passages)}")
        for row in passages:
            heading = " > ".join(json.loads(row["heading_path_json"])) or "-"
            print()
            print(f"--- #{row['ordinal']}  chars {row['start_char']}-{row['end_char']}"
                  f"  lines {row['start_line']}-{row['end_line']}  headings: {heading}")
            print(row["text"])
        return EXIT_OK
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "ingest":
            return _cmd_ingest(args)
        return _cmd_show(args)
    except storage.SchemaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
