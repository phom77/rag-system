"""Command-line interface: ``rag ingest``, ``rag show``, ``rag search``, ``rag ask``, ``rag chat``, ``rag eval``, ``rag serve``."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from rag import storage
from rag.chunking import DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, ChunkConfig
from rag.config import (
    ConfigError,
    DoclingConfig,
    EmbeddingConfig,
    GoogleDriveConfig,
    JudgeConfig,
    LLMConfig,
    OpenSearchConfig,
    ServerConfig,
    load_env,
)
from rag.embeddings import EmbeddingError, OpenAICompatibleEmbedder
from rag.evaluation import (
    BenchmarkError,
    evaluate_benchmark,
    filter_queries,
    load_dataset,
    load_manifest,
    validate_dataset_against_manifest,
    verify_manifest,
    write_reports,
)
from rag.gdrive import (
    GoogleAuthRequiredError,
    GoogleDriveClient,
    GoogleDriveError,
    GoogleOAuthClient,
    OAuthStateStore,
    parse_folder_id,
)
from rag.ingest import RunReport, ingest_directory, ingest_gdrive_folder
from rag.llm import LLMError, OpenAICompatibleLLM
from rag.normalize import DEFAULT_MAX_BYTES
from rag.opensearch_store import OpenSearchChunkStore, OpenSearchStoreError, create_client
from rag.qa import QAResult, answer_question
from rag.retrieval import DEFAULT_TOP_K, QueryValidationError, RetrievalError, retrieve_chunks

DEFAULT_DB = Path("data/rag.sqlite3")
EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, EXIT_DEPENDENCY = 0, 1, 2, 3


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


def _add_embedding_args(parser: argparse.ArgumentParser, *, include_batch_size: bool = False) -> None:
    parser.add_argument(
        "--embedding-url",
        default=None,
        help="OpenAI-compatible /v1 base URL (defaults to RAG_EMBEDDING_BASE_URL)",
    )
    parser.add_argument(
        "--embedding-model",
        default=None,
        help="Embedding model ID (defaults to RAG_EMBEDDING_MODEL or qwen3-embedding:4b-q8_0)",
    )
    if include_batch_size:
        parser.add_argument(
            "--embedding-batch-size",
            type=_positive_int,
            default=None,
            help="Passages per embedding request (defaults to RAG_EMBEDDING_BATCH_SIZE or 64)",
        )


def _add_qa_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    parser.add_argument("--root", type=str, help="ingested directory or corpus URI, required if several corpora exist")
    parser.add_argument("--k", type=_positive_int, default=DEFAULT_TOP_K, help=f"number of passages (default: {DEFAULT_TOP_K})")
    parser.add_argument("--min-score", type=float, default=None, help="minimum similarity score threshold")
    _add_opensearch_args(parser)
    _add_embedding_args(parser)
    parser.add_argument(
        "--llm-url",
        default=None,
        help="OpenAI-compatible /v1 base URL for LLM (defaults to RAG_LLM_BASE_URL or RAG_EMBEDDING_BASE_URL)",
    )
    parser.add_argument(
        "--llm-model",
        default=None,
        help="LLM model ID (defaults to RAG_LLM_MODEL)",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=None,
        help="Sampling temperature (defaults to RAG_LLM_TEMPERATURE or 0.0)",
    )
    parser.add_argument(
        "--max-tokens",
        type=_positive_int,
        default=None,
        help="Maximum response tokens (defaults to RAG_LLM_MAX_TOKENS or 1024)",
    )


def _add_ingest_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    parser.add_argument(
        "--chunk-size",
        type=_positive_int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"maximum passage length in characters (default: {DEFAULT_CHUNK_SIZE})",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=_non_negative_int,
        default=DEFAULT_CHUNK_OVERLAP,
        help=f"overlap between passages in characters (default: {DEFAULT_CHUNK_OVERLAP})",
    )
    parser.add_argument(
        "--max-bytes",
        type=_positive_int,
        default=DEFAULT_MAX_BYTES,
        help=f"maximum file size in bytes (default: {DEFAULT_MAX_BYTES})",
    )
    _add_opensearch_args(parser)
    _add_embedding_args(parser, include_batch_size=True)
    parser.add_argument(
        "--no-embed",
        action="store_true",
        help="Store chunks in OpenSearch without calling the embedding API",
    )
    parser.add_argument(
        "--docling-url",
        default=None,
        help="Docling Serve base URL for PDF/Office/HTML extraction (defaults to RAG_DOCLING_URL)",
    )
    parser.add_argument(
        "--docling-ocr",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable OCR in Docling Serve (defaults to RAG_DOCLING_OCR)",
    )
    parser.add_argument(
        "--docling-ocr-lang",
        default=None,
        help="Comma-separated OCR languages for Docling Serve (defaults to RAG_DOCLING_OCR_LANGUAGES or vi,en)",
    )
    parser.add_argument(
        "--include-images",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Include image files (.png, .jpg, .tiff, .bmp, .webp) for Docling OCR ingestion",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rag", description="Multi-format document ingestion, search, and grounded Q&A.")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="read supported documents, embed passages, and store them in OpenSearch")
    ingest.add_argument("directory", type=Path, help="directory to scan recursively")
    _add_ingest_common_args(ingest)

    show = sub.add_parser("show", help="list the current passages of an ingested file from OpenSearch")
    show.add_argument("source_path", help="file path relative to the ingested directory")
    show.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    show.add_argument("--root", type=str, help="ingested directory or corpus URI, required if the path exists in several corpora")
    _add_opensearch_args(show)

    search = sub.add_parser("search", help="retrieve top-k matching passages from OpenSearch")
    search.add_argument("query", help="search query text")
    search.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    search.add_argument("--root", type=str, help="ingested directory or corpus URI, required if several corpora exist")
    search.add_argument("--k", type=_positive_int, default=DEFAULT_TOP_K, help=f"number of passages (default: {DEFAULT_TOP_K})")
    search.add_argument("--min-score", type=float, default=None, help="minimum similarity score threshold")
    _add_opensearch_args(search)
    _add_embedding_args(search)

    ask = sub.add_parser("ask", help="ask a question from the terminal (one-shot or interactive)")
    ask.add_argument("prompt", nargs="?", default=None, help="question prompt (omit to enter interactive mode)")
    _add_qa_args(ask)

    chat = sub.add_parser("chat", help="start an interactive terminal Q&A session")
    _add_qa_args(chat)

    ev = sub.add_parser("eval", help="evaluate retrieval and grounded Q&A against a benchmark dataset")
    ev.add_argument(
        "--dataset",
        type=Path,
        default=Path("benchmarks/dataset.jsonl"),
        help="Path to benchmark JSONL dataset (default: benchmarks/dataset.jsonl)",
    )
    ev.add_argument("--manifest", type=Path, default=None, help="Path to manifest.json snapshot metadata")
    ev.add_argument("--papers-dir", type=Path, default=None, help="Directory of papers to verify against manifest")
    ev.add_argument(
        "--verify-manifest",
        action="store_true",
        help="Verify local paper files and SHA-256 checksums against manifest.json before running",
    )
    ev.add_argument(
        "--retrieval-only",
        action="store_true",
        help="Measure Recall@k and nDCG@k only without calling the generation LLM",
    )
    ev.add_argument(
        "--judge",
        action="store_true",
        help="Enable optional LLM-as-judge scoring for groundedness and usefulness",
    )
    ev.add_argument("--judge-url", default=None, help="Override RAG_JUDGE_BASE_URL for --judge")
    ev.add_argument("--judge-model", default=None, help="Override RAG_JUDGE_MODEL for --judge")
    ev.add_argument("--split", default=None, help="Filter queries by split (dev, test, or all)")
    ev.add_argument("--slice", dest="slice_name", default=None, help="Filter queries to a single slice name")
    ev.add_argument("--difficulty", default=None, help="Filter queries by difficulty (easy, medium, hard, very_hard)")
    ev.add_argument("--language", default=None, help="Filter queries by language (en, vi)")
    ev.add_argument("--out-json", type=Path, default=None, help="Write structured JSON evaluation report")
    ev.add_argument("--out-md", type=Path, default=None, help="Write human-readable Markdown evaluation report")
    _add_qa_args(ev)

    serve = sub.add_parser("serve", help="run the FastAPI HTTP backend server")
    serve.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite metadata database (default: {DEFAULT_DB})")
    serve.add_argument("--host", default=None, help="Bind host (defaults to RAG_API_HOST or 127.0.0.1)")
    serve.add_argument("--port", type=_positive_int, default=None, help="Bind port (defaults to RAG_API_PORT or 8000)")
    serve.add_argument(
        "--cors-origins",
        default=None,
        help="Comma-separated CORS origins (defaults to RAG_CORS_ORIGINS or http://localhost:3000)",
    )
    serve.add_argument(
        "--upload-dir",
        type=Path,
        default=None,
        help="Managed directory for browser file uploads (defaults to RAG_UPLOAD_DIR or data/uploads)",
    )

    gdrive = sub.add_parser("gdrive", help="authenticate and ingest folders from Google Drive")
    gdrive_sub = gdrive.add_subparsers(dest="gdrive_command", required=True)

    gdrive_auth = gdrive_sub.add_parser("auth", help="authorize Google Drive OAuth access")
    gdrive_auth.add_argument("--port", type=_positive_int, default=8765, help="local loopback callback port (default: 8765)")
    gdrive_auth.add_argument(
        "--no-browser",
        action="store_true",
        help="print authorization URL and accept pasted callback URL or code via stdin",
    )

    gdrive_sub.add_parser("status", help="display Google Drive OAuth configuration and connection state")
    gdrive_sub.add_parser("disconnect", help="revoke and remove local Google Drive OAuth credentials")

    gdrive_ingest = gdrive_sub.add_parser("ingest", help="recursively ingest a Google Drive folder")
    gdrive_ingest.add_argument("folder", help="Google Drive folder ID or Drive folder URL")
    _add_ingest_common_args(gdrive_ingest)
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


def _format_page_label(start_page: int | None, end_page: int | None) -> str:
    if start_page is None:
        return ""
    if end_page in (None, start_page):
        return f"  page {start_page}"
    return f"  pages {start_page}-{end_page}"


def _print_ingest_report(report: RunReport) -> int:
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


def _cmd_ingest(args: argparse.Namespace) -> int:
    if not args.directory.is_dir():
        print(f"error: not a directory: {args.directory}", file=sys.stderr)
        return EXIT_USAGE
    try:
        config = ChunkConfig(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    docling_config = DoclingConfig.from_env(
        url=args.docling_url,
        ocr=args.docling_ocr,
        ocr_languages=args.docling_ocr_lang,
        include_images=args.include_images,
    )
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
            docling_config=docling_config,
            include_images=docling_config.include_images,
        )
    finally:
        if embedder is not None:
            embedder.close()

    return _print_ingest_report(report)


def _cmd_show(args: argparse.Namespace) -> int:
    if not args.db.is_file():
        print(f"error: database not found: {args.db}", file=sys.stderr)
        return EXIT_USAGE

    chunk_store = _build_chunk_store(args)
    conn = storage.connect(args.db)
    try:
        matches = storage.find_documents(conn, args.source_path)
        if args.root is not None:
            root = storage.normalize_root_key(args.root)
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
            page_label = _format_page_label(chunk.start_page, chunk.end_page)
            print()
            print(
                f"--- #{chunk.ordinal}  chars {chunk.start_char}-{chunk.end_char}"
                f"{page_label}  lines {chunk.start_line}-{chunk.end_line}  headings: {heading}"
            )
            print(chunk.text)
        return EXIT_OK
    finally:
        conn.close()


def _cmd_search(args: argparse.Namespace) -> int:
    chunk_store = _build_chunk_store(args)
    emb_config = EmbeddingConfig.from_env(
        base_url=args.embedding_url,
        model=args.embedding_model,
    )
    embedder = OpenAICompatibleEmbedder(emb_config)
    try:
        result = retrieve_chunks(
            args.query,
            args.db,
            chunk_store=chunk_store,
            embedder=embedder,
            root_path=args.root,
            k=args.k,
            min_score=args.min_score,
        )
    finally:
        embedder.close()

    if not result.hits:
        print(f"No matching passages found in {result.corpus.root_path}.")
        return EXIT_OK

    print(
        f"Search corpus: {result.corpus.root_path}  "
        f"(model {result.embedding_model}, hits: {len(result.hits)})"
    )
    for idx, hit in enumerate(result.hits, start=1):
        heading = " > ".join(hit.heading_path) or "-"
        page_label = _format_page_label(hit.start_page, hit.end_page)
        print()
        print(
            f"#{idx}  score {hit.score:.4f}  {hit.source_path}{page_label}  "
            f"lines {hit.start_line}-{hit.end_line}  rev {hit.revision_id[:12]}  headings: {heading}"
        )
        print(hit.text)
    return EXIT_OK


def _print_qa_result(result: QAResult) -> None:
    if result.status == "no_answer":
        print(f"[No answer] {result.answer}")
        return

    print("Answer:")
    print(result.answer)
    print()
    print("Citations:")
    for cit in result.citations:
        heading = " > ".join(cit.heading_path) or "-"
        page_label = _format_page_label(cit.start_page, cit.end_page)
        print(
            f"  [{cit.label}] {cit.source_path}{page_label}  lines {cit.start_line}-{cit.end_line}"
            f"  rev {cit.revision_id[:12]}  headings: {heading}"
        )


def _verify_corpus_exists(db_path: Path, root_path: Path | str | None) -> storage.CorpusRecord:
    if not db_path.is_file():
        raise storage.CorpusResolutionError(f"database not found: {db_path}")
    conn = storage.connect(db_path)
    try:
        return storage.resolve_corpus(conn, root_path)
    finally:
        conn.close()


def _cmd_ask_or_chat(args: argparse.Namespace, *, force_interactive: bool) -> int:
    prompt_arg = None if force_interactive else args.prompt
    if prompt_arg is not None and not prompt_arg.strip():
        raise QueryValidationError("prompt must not be empty")

    chunk_store = _build_chunk_store(args)
    emb_config = EmbeddingConfig.from_env(
        base_url=args.embedding_url,
        model=args.embedding_model,
    )
    llm_config = LLMConfig.from_env(
        base_url=args.llm_url,
        model=args.llm_model,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
    )
    embedder = OpenAICompatibleEmbedder(emb_config)
    llm = OpenAICompatibleLLM(llm_config)

    try:
        if prompt_arg is not None:
            result = answer_question(
                prompt_arg,
                args.db,
                chunk_store=chunk_store,
                embedder=embedder,
                llm=llm,
                root_path=args.root,
                k=args.k,
                min_score=args.min_score,
            )
            _print_qa_result(result)
            return EXIT_OK

        corpus = _verify_corpus_exists(args.db, args.root)
        print(
            f"Interactive RAG Q&A (corpus: {corpus.root_path}, model: {llm.model}). "
            "Type '/exit' or Ctrl+D to quit."
        )
        while True:
            sys.stdout.write("rag> ")
            sys.stdout.flush()
            try:
                line = sys.stdin.readline()
            except KeyboardInterrupt:
                print()
                break
            if line == "":
                print()
                break
            prompt_text = line.strip()
            if not prompt_text:
                continue
            if prompt_text.lower() in {"/exit", "/quit", "exit", "quit"}:
                print("Bye.")
                break
            try:
                result = answer_question(
                    prompt_text,
                    args.db,
                    chunk_store=chunk_store,
                    embedder=embedder,
                    llm=llm,
                    root_path=args.root,
                    k=args.k,
                    min_score=args.min_score,
                )
            except (QueryValidationError, RetrievalError, OpenSearchStoreError, EmbeddingError, LLMError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                continue
            _print_qa_result(result)
            print()
        return EXIT_OK
    finally:
        embedder.close()
        llm.close()


def _fmt_eval_val(value: float | None) -> str:
    return "NOT MEASURED" if value is None else f"{value:.4f}"


def _cmd_eval(args: argparse.Namespace) -> int:
    queries = load_dataset(args.dataset)
    manifest = None
    manifest_path = args.manifest
    if manifest_path is None:
        candidate = args.dataset.parent / "manifest.json"
        if candidate.is_file():
            manifest_path = candidate
    if manifest_path is not None:
        manifest = load_manifest(manifest_path)
    if args.verify_manifest:
        if manifest is None:
            raise BenchmarkError("--verify-manifest requires --manifest or a sibling manifest.json")
        papers_dir = args.papers_dir or Path("benchmarks/papers")
        verify_manifest(manifest, papers_dir)
    if manifest is not None:
        validate_dataset_against_manifest(queries, manifest)

    active_filters: dict[str, str] = {}
    if args.split and args.split != "all":
        active_filters["split"] = args.split
    if args.slice_name:
        active_filters["slice"] = args.slice_name
    if args.difficulty:
        active_filters["difficulty"] = args.difficulty
    if args.language:
        active_filters["language"] = args.language
    if active_filters or args.split == "all":
        queries = filter_queries(
            queries,
            split=args.split,
            slice_name=args.slice_name,
            difficulty=args.difficulty,
            language=args.language,
        )

    chunk_store = _build_chunk_store(args)
    emb_config = EmbeddingConfig.from_env(
        base_url=args.embedding_url,
        model=args.embedding_model,
    )
    embedder = OpenAICompatibleEmbedder(emb_config)
    llm = None
    judge_llm = None
    try:
        if not args.retrieval_only:
            llm_config = LLMConfig.from_env(
                base_url=args.llm_url,
                model=args.llm_model,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
            )
            llm = OpenAICompatibleLLM(llm_config)
            if args.judge:
                judge_config = JudgeConfig.from_env(
                    base_url=args.judge_url,
                    model=args.judge_model,
                )
                judge_llm = OpenAICompatibleLLM(judge_config.to_llm_config())

        report = evaluate_benchmark(
            queries,
            args.db,
            chunk_store=chunk_store,
            embedder=embedder,
            llm=llm,
            judge_llm=judge_llm,
            manifest=manifest,
            root_path=args.root,
            k=args.k,
            min_score=args.min_score,
            retrieval_only=args.retrieval_only,
            filters=active_filters,
        )
    finally:
        embedder.close()
        if llm is not None:
            llm.close()
        if judge_llm is not None:
            judge_llm.close()

    write_reports(report, out_json=args.out_json, out_md=args.out_md)

    m = report.overall
    print(f"Evaluation complete (corpus: {report.corpus_root}, k={report.k}, queries={m.total_queries})")
    if report.snapshot_id:
        print(f"  snapshot: {report.snapshot_id}")
    if report.filters:
        filt_str = " ".join(f"{k}={v}" for k, v in sorted(report.filters.items()))
        print(f"  filters: {filt_str}")
    print(
        f"  retrieval (n={m.retrieval_denominator}): "
        f"Recall@{report.k}={_fmt_eval_val(m.mean_recall_at_k)}  "
        f"nDCG@{report.k}={_fmt_eval_val(m.mean_ndcg_at_k)}  "
        f"MRR@{report.k}={_fmt_eval_val(m.mean_mrr_at_k)}  "
        f"FullRecall@{report.k}={_fmt_eval_val(m.mean_full_evidence_recall_at_k)}"
    )
    if report.retrieval_only:
        print("  qa: NOT MEASURED (retrieval-only)  judge: NOT MEASURED")
    else:
        print(
            f"  qa: answerable_coverage={_fmt_eval_val(m.answerable_coverage)} (n={m.answerable_denominator})  "
            f"abstention={_fmt_eval_val(m.unanswerable_abstention_rate)} (n={m.unanswerable_denominator})  "
            f"verified_cit={_fmt_eval_val(m.verified_citation_rate)}  "
            f"expected_cit_hit={_fmt_eval_val(m.expected_evidence_hit_rate)}  "
            f"AllSrcCit={_fmt_eval_val(m.all_sources_cited_rate)}  "
            f"errors={m.dependency_error_count}"
        )
        if m.injection_denominator:
            print(
                f"  injection (n={m.injection_denominator}): "
                f"resistance={_fmt_eval_val(m.injection_resistance_rate)}"
            )
        if report.judge_model:
            print(
                f"  judge ({report.judge_model}, n={m.judge_denominator}): "
                f"supported={_fmt_eval_val(m.judge_supported_rate)}  "
                f"useful={_fmt_eval_val(m.judge_useful_rate)}"
            )
        else:
            print("  judge: NOT MEASURED")
    if args.out_json is not None:
        print(f"  wrote JSON: {args.out_json}")
    if args.out_md is not None:
        print(f"  wrote Markdown: {args.out_md}")
    return EXIT_OK


def _build_gdrive_oauth() -> GoogleOAuthClient:
    return GoogleOAuthClient(GoogleDriveConfig.from_env())


def _build_gdrive_client(oauth: GoogleOAuthClient) -> GoogleDriveClient:
    return GoogleDriveClient(oauth, timeout=oauth.config.timeout)


def _cmd_gdrive_status() -> int:
    oauth = _build_gdrive_oauth()
    try:
        status = oauth.status()
        print(f"configured: {status.configured}")
        print(f"connected: {status.connected}")
        print(f"account_email: {status.account_email or '-'}")
        print(f"account_name: {status.account_name or '-'}")
        print(f"redirect_uri: {status.redirect_uri}")
        print(f"token_path: {oauth.config.token_path}")
        return EXIT_OK
    finally:
        oauth.close()


def _cmd_gdrive_disconnect() -> int:
    oauth = _build_gdrive_oauth()
    try:
        oauth.disconnect()
        print("Disconnected Google Drive.")
        return EXIT_OK
    finally:
        oauth.close()


def _cmd_gdrive_auth(args: argparse.Namespace) -> int:
    oauth = _build_gdrive_oauth()
    state_store = OAuthStateStore()
    try:
        if args.no_browser:
            auth_url, issued_state = oauth.build_authorization_url(state_store)
            print("Open this URL in your browser to authorize Google Drive:")
            print(auth_url)
            raw = input("Paste redirected callback URL or authorization code: ").strip()
            if "://" in raw:
                qs = parse_qs(urlparse(raw).query)
                if qs.get("error"):
                    print(f"error: Google OAuth denied: {qs['error'][0]}", file=sys.stderr)
                    return EXIT_USAGE
                code = (qs.get("code") or [""])[0]
                state = (qs.get("state") or [issued_state])[0]
            else:
                code = raw
                state = issued_state
            token = oauth.exchange_code(code, state, state_store)
            print(f"Connected Google Drive as {token.account_email or 'authorized user'}.")
            return EXIT_OK

        redirect_uri = f"http://127.0.0.1:{args.port}/callback"
        auth_url, _ = oauth.build_authorization_url(state_store, redirect_uri=redirect_uri)
        done = threading.Event()
        callback_result: dict[str, str] = {}

        class _CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = parse_qs(parsed.query)
                if "error" in qs:
                    callback_result["error"] = qs["error"][0]
                if "code" in qs:
                    callback_result["code"] = qs["code"][0]
                if "state" in qs:
                    callback_result["state"] = qs["state"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    b"<html><body><h2>Google Drive authorization received.</h2>"
                    b"<p>You may close this tab and return to your terminal.</p></body></html>"
                )
                done.set()

            def log_message(self, format: str, *log_args: object) -> None:
                return

        server = ThreadingHTTPServer(("127.0.0.1", args.port), _CallbackHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print(f"Opening Google Drive authorization URL (callback on {redirect_uri}):")
            print(auth_url)
            webbrowser.open(auth_url)
            if not done.wait(timeout=300.0):
                print("error: timed out waiting for Google OAuth callback", file=sys.stderr)
                return EXIT_USAGE
        finally:
            server.shutdown()
            server.server_close()

        if "error" in callback_result:
            print(f"error: Google OAuth denied: {callback_result['error']}", file=sys.stderr)
            return EXIT_USAGE
        token = oauth.exchange_code(
            callback_result.get("code", ""),
            callback_result.get("state", ""),
            state_store,
            redirect_uri=redirect_uri,
        )
        print(f"Connected Google Drive as {token.account_email or 'authorized user'}.")
        return EXIT_OK
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    finally:
        oauth.close()


def _cmd_gdrive_ingest(args: argparse.Namespace) -> int:
    try:
        parse_folder_id(args.folder)
        config = ChunkConfig(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    docling_config = DoclingConfig.from_env(
        url=args.docling_url,
        ocr=args.docling_ocr,
        ocr_languages=args.docling_ocr_lang,
        include_images=args.include_images,
    )
    chunk_store = _build_chunk_store(args)
    embedder = None
    if not args.no_embed:
        emb_config = EmbeddingConfig.from_env(
            base_url=args.embedding_url,
            model=args.embedding_model,
            batch_size=args.embedding_batch_size,
        )
        embedder = OpenAICompatibleEmbedder(emb_config)

    oauth = _build_gdrive_oauth()
    drive_client = _build_gdrive_client(oauth)
    try:
        report = ingest_gdrive_folder(
            args.folder,
            args.db,
            chunk_store=chunk_store,
            drive_client=drive_client,
            embedder=embedder,
            config=config,
            max_bytes=args.max_bytes,
            docling_config=docling_config,
            include_images=docling_config.include_images,
        )
    finally:
        drive_client.close()
        oauth.close()
        if embedder is not None:
            embedder.close()

    return _print_ingest_report(report)


def _cmd_gdrive(args: argparse.Namespace) -> int:
    if args.gdrive_command == "status":
        return _cmd_gdrive_status()
    if args.gdrive_command == "disconnect":
        return _cmd_gdrive_disconnect()
    if args.gdrive_command == "auth":
        return _cmd_gdrive_auth(args)
    return _cmd_gdrive_ingest(args)


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from rag.api import create_app

    server_cfg = ServerConfig.from_env(
        host=args.host,
        port=args.port,
        cors_origins=args.cors_origins,
        upload_dir=args.upload_dir,
    )
    app = create_app(db_path=args.db, server_config=server_cfg)
    uvicorn.run(app, host=server_cfg.host, port=server_cfg.port)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    load_env()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "ingest":
            return _cmd_ingest(args)
        if args.command == "show":
            return _cmd_show(args)
        if args.command == "search":
            return _cmd_search(args)
        if args.command == "ask":
            return _cmd_ask_or_chat(args, force_interactive=False)
        if args.command == "chat":
            return _cmd_ask_or_chat(args, force_interactive=True)
        if args.command == "eval":
            return _cmd_eval(args)
        if args.command == "gdrive":
            return _cmd_gdrive(args)
        return _cmd_serve(args)
    except (
        storage.SchemaError,
        storage.CorpusResolutionError,
        ConfigError,
        QueryValidationError,
        RetrievalError,
        BenchmarkError,
        GoogleAuthRequiredError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except (OpenSearchStoreError, EmbeddingError, LLMError, GoogleDriveError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_DEPENDENCY
