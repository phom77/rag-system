"""FastAPI REST API for corpus management, ingestion, search, grounded Q&A, and evaluation."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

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
)
from rag.discovery import is_supported_filename
from rag.docling_client import DoclingConversionError, DoclingServeClient, DoclingServiceUnavailableError
from rag.embeddings import Embedder, EmbeddingError, OpenAICompatibleEmbedder
from rag.evaluation import (
    BenchmarkError,
    evaluate_benchmark,
    filter_queries,
    format_report_json,
    load_dataset,
    load_manifest,
    validate_dataset_against_manifest,
    verify_manifest,
)
from rag.gdrive import (
    GoogleAuthRequiredError,
    GoogleDriveAPIError,
    GoogleDriveClient,
    GoogleDriveError,
    GoogleOAuthClient,
    OAuthStateStore,
    parse_folder_id,
)
from rag.ingest import OUTCOMES, FileResult, RunReport, ingest_directory, ingest_gdrive_folder
from rag.llm import ChatLLM, LLMError, OpenAICompatibleLLM
from rag.normalize import DEFAULT_MAX_BYTES
from rag.opensearch_store import ChunkStore, OpenSearchChunkStore, OpenSearchStoreError, create_client
from rag.retrieval import DEFAULT_TOP_K, QueryValidationError, RetrievalError, retrieve_chunks

_SAFE_SLUG = re.compile(r"[^A-Za-z0-9._-]+")
_UPLOAD_CHUNK_BYTES = 64 * 1024


class HealthResponse(BaseModel):
    status: str
    sqlite: str
    opensearch: str
    docling: str
    embedding_model: str
    embedding_configured: bool
    llm_model: str | None
    llm_configured: bool


class CorpusItem(BaseModel):
    corpus_id: str
    root_path: str
    created_at: str
    active_documents: int
    embedding_models: list[str]


class DocumentItem(BaseModel):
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


class DocumentsPageResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[DocumentItem]


class ChunkItem(BaseModel):
    chunk_id: str
    ordinal: int
    text: str
    start_char: int
    end_char: int
    start_line: int
    end_line: int
    start_page: int | None
    end_page: int | None
    parser: str | None
    heading_path: list[str]
    embedding_model: str | None
    embedding_dim: int | None


class DocumentChunksResponse(BaseModel):
    document: DocumentItem
    chunks: list[ChunkItem]


class DeleteDocumentResponse(BaseModel):
    doc_id: str
    source_path: str
    status: str


class IngestDirectoryRequest(BaseModel):
    directory: str
    chunk_size: int = Field(default=DEFAULT_CHUNK_SIZE, ge=1)
    chunk_overlap: int = Field(default=DEFAULT_CHUNK_OVERLAP, ge=0)
    max_bytes: int = Field(default=DEFAULT_MAX_BYTES, ge=1)
    no_embed: bool = False
    embedding_model: str | None = None
    docling_ocr: bool | None = None
    docling_ocr_lang: str | None = None
    include_images: bool | None = None


class IngestFileOutcome(BaseModel):
    source_path: str
    outcome: str
    reason: str | None = None
    passages: int = 0


class IngestResponse(BaseModel):
    root: str
    run_id: int
    counts: dict[str, int]
    total_passages: int
    files: list[IngestFileOutcome]


class GoogleDriveAuthStatusResponse(BaseModel):
    configured: bool
    connected: bool
    account_email: str | None = None
    account_name: str | None = None
    redirect_uri: str
    scopes: list[str]


class GoogleDriveAuthStartResponse(BaseModel):
    auth_url: str
    state: str


class GoogleDriveDisconnectResponse(BaseModel):
    disconnected: bool


class GoogleDriveFolderItem(BaseModel):
    id: str
    name: str
    modified_time: str | None = None


class GoogleDriveFoldersResponse(BaseModel):
    items: list[GoogleDriveFolderItem]
    next_page_token: str | None = None


class IngestGoogleDriveRequest(BaseModel):
    folder_id: str
    chunk_size: int = Field(default=DEFAULT_CHUNK_SIZE, ge=1)
    chunk_overlap: int = Field(default=DEFAULT_CHUNK_OVERLAP, ge=0)
    max_bytes: int = Field(default=DEFAULT_MAX_BYTES, ge=1)
    no_embed: bool = False
    embedding_model: str | None = None
    docling_ocr: bool | None = None
    docling_ocr_lang: str | None = None
    include_images: bool | None = None


class SearchRequest(BaseModel):
    query: str
    corpus_id: str | None = None
    root: str | None = None
    k: int = Field(default=DEFAULT_TOP_K, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0)
    embedding_model: str | None = None


class SearchHitItem(BaseModel):
    chunk_id: str
    doc_id: str
    source_path: str
    revision_id: str
    ordinal: int
    text: str
    start_char: int
    end_char: int
    start_line: int
    end_line: int
    start_page: int | None
    end_page: int | None
    parser: str | None
    heading_path: list[str]
    score: float


class SearchResponse(BaseModel):
    corpus_id: str
    root_path: str
    query: str
    embedding_model: str
    hits: list[SearchHitItem]


class AskRequest(BaseModel):
    question: str
    corpus_id: str | None = None
    root: str | None = None
    k: int = Field(default=DEFAULT_TOP_K, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0)
    embedding_model: str | None = None
    llm_model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)


class CitationItem(BaseModel):
    label: str
    chunk_id: str
    source_path: str
    revision_id: str
    start_line: int
    end_line: int
    start_page: int | None
    end_page: int | None
    parser: str | None
    heading_path: list[str]
    score: float
    text: str | None = None


class AskResponse(BaseModel):
    status: str
    question: str
    answer: str
    citations: list[CitationItem]
    corpus_id: str
    root_path: str
    embedding_model: str
    llm_model: str
    retrieved_count: int
    reason: str | None = None


class EvalRequest(BaseModel):
    dataset_path: str = "benchmarks/dataset.jsonl"
    manifest_path: str | None = None
    papers_dir: str | None = None
    verify_manifest: bool = False
    corpus_id: str | None = None
    root: str | None = None
    k: int = Field(default=DEFAULT_TOP_K, ge=1, le=50)
    min_score: float | None = Field(default=None, ge=0.0)
    retrieval_only: bool = False
    judge: bool = False
    embedding_model: str | None = None
    llm_model: str | None = None
    judge_model: str | None = None
    split: str | None = None
    slice: str | None = None
    difficulty: str | None = None
    language: str | None = None


def _resolve_target_root(db_path: Path, corpus_id: str | None, root: str | None) -> Path | str | None:
    if corpus_id:
        if not db_path.is_file():
            raise storage.CorpusResolutionError(f"database not found: {db_path}")
        conn = storage.connect(db_path)
        try:
            corpus = storage.resolve_corpus_by_id(conn, corpus_id)
            return corpus.root_path
        finally:
            conn.close()
    if root:
        return root
    return None


def _default_chunk_store() -> OpenSearchChunkStore:
    cfg = OpenSearchConfig.from_env()
    client = create_client(cfg)
    store = OpenSearchChunkStore(
        client,
        index_name=cfg.index_name,
        number_of_shards=cfg.number_of_shards,
        number_of_replicas=cfg.number_of_replicas,
    )
    store.ping()
    return store


def _default_embedder(model: str | None = None) -> OpenAICompatibleEmbedder:
    cfg = EmbeddingConfig.from_env(model=model)
    return OpenAICompatibleEmbedder(cfg)


def _default_llm(
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> OpenAICompatibleLLM:
    cfg = LLMConfig.from_env(model=model, temperature=temperature, max_tokens=max_tokens)
    return OpenAICompatibleLLM(cfg)


def _default_judge_llm(model: str | None = None) -> OpenAICompatibleLLM:
    cfg = JudgeConfig.from_env(model=model)
    return OpenAICompatibleLLM(cfg.to_llm_config())


def _default_docling_client(cfg: DoclingConfig) -> DoclingServeClient:
    return DoclingServeClient(cfg)


def _default_gdrive_oauth() -> GoogleOAuthClient:
    return GoogleOAuthClient(GoogleDriveConfig.from_env())


def _default_gdrive_client(oauth: GoogleOAuthClient) -> GoogleDriveClient:
    return GoogleDriveClient(oauth, timeout=oauth.config.timeout)


def _append_query_params(url: str, params: dict[str, str]) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{urlencode(params)}"


def _ingest_report_to_response(report: RunReport) -> IngestResponse:
    return IngestResponse(
        root=str(report.root),
        run_id=report.run_id,
        counts=report.counts,
        total_passages=report.total_passages,
        files=[
            IngestFileOutcome(
                source_path=r.source_path,
                outcome=r.outcome,
                reason=r.reason,
                passages=r.passages,
            )
            for r in report.results
        ],
    )


def _close_if_supported(stack: ExitStack, obj: object | None) -> None:
    close_fn = getattr(obj, "close", None)
    if callable(close_fn):
        stack.callback(close_fn)


def _sanitize_corpus_slug(name: str) -> str:
    cleaned = _SAFE_SLUG.sub("-", (name or "").strip()).strip(".-")
    return cleaned or "default"


def _sanitize_upload_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    leaf = filename.replace("\\", "/").split("/")[-1].strip()
    if not leaf or leaf in {".", ".."} or "/" in leaf or "\x00" in leaf:
        return None
    return leaf


def _doc_to_model(doc: storage.DocumentRecord) -> DocumentItem:
    return DocumentItem(
        doc_id=doc.doc_id,
        corpus_id=doc.corpus_id,
        root_path=doc.root_path,
        source_path=doc.source_path,
        status=doc.status,
        current_revision_id=doc.current_revision_id,
        current_config_id=doc.current_config_id,
        current_embedding_model=doc.current_embedding_model,
        source_sha256=doc.source_sha256,
        parser=doc.parser,
        updated_at=doc.updated_at,
        external_id=doc.external_id,
    )


def create_app(
    *,
    db_path: Path = Path("data/rag.sqlite3"),
    server_config: ServerConfig | None = None,
    chunk_store_factory: Callable[[], ChunkStore] | None = None,
    embedder_factory: Callable[[str | None], Embedder] | None = None,
    llm_factory: Callable[[str | None, float | None, int | None], ChatLLM] | None = None,
    judge_llm_factory: Callable[[str | None], ChatLLM] | None = None,
    docling_client_factory: Callable[[DoclingConfig], DoclingServeClient] | None = None,
    gdrive_oauth_factory: Callable[[], GoogleOAuthClient] | None = None,
    gdrive_client_factory: Callable[[GoogleOAuthClient], GoogleDriveClient] | None = None,
) -> FastAPI:
    """Build the FastAPI application with optional dependency overrides for testing."""
    srv_cfg = server_config or ServerConfig.from_env()
    store_fn = chunk_store_factory or _default_chunk_store
    emb_fn = embedder_factory or _default_embedder
    llm_fn = llm_factory or _default_llm
    judge_fn = judge_llm_factory or _default_judge_llm
    docling_fn = docling_client_factory or _default_docling_client
    gdrive_oauth_fn = gdrive_oauth_factory or _default_gdrive_oauth
    gdrive_client_fn = gdrive_client_factory or _default_gdrive_client
    gdrive_state_store = OAuthStateStore()

    app = FastAPI(title="RAG API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(srv_cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ConfigError)
    @app.exception_handler(QueryValidationError)
    @app.exception_handler(RetrievalError)
    @app.exception_handler(BenchmarkError)
    @app.exception_handler(storage.CorpusResolutionError)
    @app.exception_handler(storage.SchemaError)
    @app.exception_handler(ValueError)
    def _handle_bad_request(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(GoogleAuthRequiredError)
    def _handle_google_auth_required(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=401, content={"detail": str(exc)})

    @app.exception_handler(OpenSearchStoreError)
    @app.exception_handler(EmbeddingError)
    @app.exception_handler(LLMError)
    @app.exception_handler(DoclingServiceUnavailableError)
    @app.exception_handler(DoclingConversionError)
    @app.exception_handler(GoogleDriveAPIError)
    @app.exception_handler(GoogleDriveError)
    def _handle_dependency_error(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        sqlite_status = "not_initialized"
        if db_path.is_file():
            try:
                conn = storage.connect(db_path)
                conn.close()
                sqlite_status = "ok"
            except Exception:
                sqlite_status = "error"

        opensearch_status = "unreachable"
        try:
            store_fn()
            opensearch_status = "ok"
        except Exception:
            opensearch_status = "unreachable"

        docling_cfg = DoclingConfig.from_env()
        docling_status = "unreachable"
        try:
            d_client = docling_fn(docling_cfg)
            try:
                docling_status = "ok" if d_client.health() else "unreachable"
            finally:
                close_fn = getattr(d_client, "close", None)
                if callable(close_fn):
                    close_fn()
        except Exception:
            docling_status = "unreachable"

        emb_model = os.getenv("RAG_EMBEDDING_MODEL", "qwen3-embedding:4b-q8_0").strip() or "qwen3-embedding:4b-q8_0"
        emb_configured = bool((os.getenv("RAG_EMBEDDING_BASE_URL") or "").strip())
        llm_model = (os.getenv("RAG_LLM_MODEL") or "").strip() or None
        llm_configured = bool(
            llm_model
            and ((os.getenv("RAG_LLM_BASE_URL") or os.getenv("RAG_EMBEDDING_BASE_URL") or "").strip())
        )
        overall = "ok" if opensearch_status == "ok" and sqlite_status != "error" else "degraded"
        return HealthResponse(
            status=overall,
            sqlite=sqlite_status,
            opensearch=opensearch_status,
            docling=docling_status,
            embedding_model=emb_model,
            embedding_configured=emb_configured,
            llm_model=llm_model,
            llm_configured=llm_configured,
        )

    @app.get("/api/v1/corpora", response_model=list[CorpusItem])
    def get_corpora() -> list[CorpusItem]:
        if not db_path.is_file():
            return []
        conn = storage.connect(db_path)
        try:
            return [
                CorpusItem(
                    corpus_id=c.corpus_id,
                    root_path=c.root_path,
                    created_at=c.created_at,
                    active_documents=c.active_documents,
                    embedding_models=list(c.embedding_models),
                )
                for c in storage.list_corpora(conn)
            ]
        finally:
            conn.close()

    @app.get("/api/v1/documents", response_model=DocumentsPageResponse)
    def get_documents(
        corpus_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> DocumentsPageResponse:
        if not db_path.is_file():
            return DocumentsPageResponse(total=0, limit=limit, offset=offset, items=[])
        conn = storage.connect(db_path)
        try:
            total, records = storage.list_documents(conn, corpus_id=corpus_id, limit=limit, offset=offset)
            return DocumentsPageResponse(
                total=total,
                limit=limit,
                offset=offset,
                items=[_doc_to_model(doc) for doc in records],
            )
        finally:
            conn.close()

    @app.get("/api/v1/documents/{doc_id}/chunks", response_model=DocumentChunksResponse)
    def get_document_chunks(doc_id: str) -> DocumentChunksResponse:
        if not db_path.is_file():
            raise HTTPException(status_code=404, detail=f"active document not found: {doc_id}")
        conn = storage.connect(db_path)
        try:
            doc = storage.get_document_record(conn, doc_id)
        finally:
            conn.close()
        if doc is None or doc.status != "active":
            raise HTTPException(status_code=404, detail=f"active document not found: {doc_id}")

        store = store_fn()
        passages = store.current_passages(doc_id)
        return DocumentChunksResponse(
            document=_doc_to_model(doc),
            chunks=[
                ChunkItem(
                    chunk_id=c.chunk_id,
                    ordinal=c.ordinal,
                    text=c.text,
                    start_char=c.start_char,
                    end_char=c.end_char,
                    start_line=c.start_line,
                    end_line=c.end_line,
                    start_page=c.start_page,
                    end_page=c.end_page,
                    parser=c.parser,
                    heading_path=list(c.heading_path),
                    embedding_model=c.embedding_model,
                    embedding_dim=c.embedding_dim,
                )
                for c in passages
            ],
        )

    @app.delete("/api/v1/documents/{doc_id}", response_model=DeleteDocumentResponse)
    def delete_document(doc_id: str) -> DeleteDocumentResponse:
        if not db_path.is_file():
            raise HTTPException(status_code=404, detail=f"active document not found: {doc_id}")
        conn = storage.connect(db_path)
        try:
            doc = storage.get_document_record(conn, doc_id)
            if doc is None or doc.status != "active":
                raise HTTPException(status_code=404, detail=f"active document not found: {doc_id}")
            store = store_fn()
            store.mark_removed([doc_id])
            storage.apply_removed(conn, [doc_id])
        finally:
            conn.close()

        if doc.root_path.startswith("gdrive://"):
            managed_upload = False
        else:
            upload_root = srv_cfg.upload_dir.resolve()
            doc_root = Path(doc.root_path).resolve()
            try:
                doc_root.relative_to(upload_root)
                managed_upload = True
            except ValueError:
                managed_upload = False
            if managed_upload:
                candidate = (doc_root / doc.source_path).resolve()
                try:
                    candidate.relative_to(doc_root)
                    if candidate.is_file():
                        candidate.unlink()
                except ValueError:
                    pass

        return DeleteDocumentResponse(doc_id=doc_id, source_path=doc.source_path, status="removed")

    @app.post("/api/v1/ingest/directory", response_model=IngestResponse)
    def ingest_dir_endpoint(body: IngestDirectoryRequest) -> IngestResponse:
        target = Path(body.directory)
        if not target.is_dir():
            raise HTTPException(status_code=400, detail=f"not a directory: {body.directory}")

        chunk_cfg = ChunkConfig(chunk_size=body.chunk_size, chunk_overlap=body.chunk_overlap)
        docling_cfg = DoclingConfig.from_env(
            ocr=body.docling_ocr,
            ocr_languages=body.docling_ocr_lang,
            include_images=body.include_images,
        )
        store = store_fn()
        with ExitStack() as stack:
            embedder = None if body.no_embed else emb_fn(body.embedding_model)
            _close_if_supported(stack, embedder)
            d_client = docling_fn(docling_cfg)
            _close_if_supported(stack, d_client)
            report = ingest_directory(
                target,
                db_path,
                chunk_store=store,
                embedder=embedder,
                config=chunk_cfg,
                max_bytes=body.max_bytes,
                docling_client=d_client,
                docling_config=docling_cfg,
                include_images=docling_cfg.include_images,
            )

        return _ingest_report_to_response(report)

    @app.get("/api/v1/connectors/gdrive/auth/status", response_model=GoogleDriveAuthStatusResponse)
    def gdrive_auth_status() -> GoogleDriveAuthStatusResponse:
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            status = oauth.status()
        return GoogleDriveAuthStatusResponse(
            configured=status.configured,
            connected=status.connected,
            account_email=status.account_email,
            account_name=status.account_name,
            redirect_uri=status.redirect_uri,
            scopes=list(status.scopes),
        )

    @app.post("/api/v1/connectors/gdrive/auth/start", response_model=GoogleDriveAuthStartResponse)
    def gdrive_auth_start() -> GoogleDriveAuthStartResponse:
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            auth_url, state = oauth.build_authorization_url(gdrive_state_store)
        return GoogleDriveAuthStartResponse(auth_url=auth_url, state=state)

    @app.get("/api/v1/connectors/gdrive/auth/callback")
    def gdrive_auth_callback(
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ) -> RedirectResponse:
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            frontend_url = oauth.config.frontend_redirect_url

            if error:
                if state:
                    gdrive_state_store.consume(state)
                safe_reason = re.sub(r"[^A-Za-z0-9_.-]+", "_", error.strip())[:64] or "oauth_denied"
                target = _append_query_params(frontend_url, {"gdrive_auth": "error", "reason": safe_reason})
                return RedirectResponse(url=target, status_code=302)

            if not code or not state:
                raise HTTPException(status_code=400, detail="missing OAuth code or state")

            try:
                oauth.exchange_code(code, state, gdrive_state_store)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except GoogleDriveError:
                target = _append_query_params(
                    frontend_url,
                    {"gdrive_auth": "error", "reason": "token_exchange_failed"},
                )
                return RedirectResponse(url=target, status_code=302)

        return RedirectResponse(url=_append_query_params(frontend_url, {"gdrive_auth": "connected"}), status_code=302)

    @app.post("/api/v1/connectors/gdrive/auth/disconnect", response_model=GoogleDriveDisconnectResponse)
    def gdrive_auth_disconnect() -> GoogleDriveDisconnectResponse:
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            oauth.disconnect()
        return GoogleDriveDisconnectResponse(disconnected=True)

    @app.get("/api/v1/connectors/gdrive/folders", response_model=GoogleDriveFoldersResponse)
    def gdrive_list_folders(
        parent_id: str | None = None,
        query: str | None = None,
        page_token: str | None = None,
    ) -> GoogleDriveFoldersResponse:
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            drive = gdrive_client_fn(oauth)
            _close_if_supported(stack, drive)
            items, next_token = drive.list_folders(parent_id=parent_id, query=query, page_token=page_token)
        return GoogleDriveFoldersResponse(
            items=[
                GoogleDriveFolderItem(id=item.id, name=item.name, modified_time=item.modified_time)
                for item in items
            ],
            next_page_token=next_token,
        )

    @app.post("/api/v1/ingest/gdrive", response_model=IngestResponse)
    def ingest_gdrive_endpoint(body: IngestGoogleDriveRequest) -> IngestResponse:
        parse_folder_id(body.folder_id)
        chunk_cfg = ChunkConfig(chunk_size=body.chunk_size, chunk_overlap=body.chunk_overlap)
        docling_cfg = DoclingConfig.from_env(
            ocr=body.docling_ocr,
            ocr_languages=body.docling_ocr_lang,
            include_images=body.include_images,
        )
        store = store_fn()
        with ExitStack() as stack:
            oauth = gdrive_oauth_fn()
            _close_if_supported(stack, oauth)
            drive = gdrive_client_fn(oauth)
            _close_if_supported(stack, drive)
            embedder = None if body.no_embed else emb_fn(body.embedding_model)
            _close_if_supported(stack, embedder)
            d_client = docling_fn(docling_cfg)
            _close_if_supported(stack, d_client)
            report = ingest_gdrive_folder(
                body.folder_id,
                db_path,
                chunk_store=store,
                drive_client=drive,
                embedder=embedder,
                config=chunk_cfg,
                max_bytes=body.max_bytes,
                docling_client=d_client,
                docling_config=docling_cfg,
                include_images=docling_cfg.include_images,
            )
        return _ingest_report_to_response(report)

    @app.post("/api/v1/ingest/upload", response_model=IngestResponse)
    def ingest_upload_endpoint(
        files: list[UploadFile] = File(...),
        corpus_name: str = Form("default"),
        chunk_size: int = Form(DEFAULT_CHUNK_SIZE),
        chunk_overlap: int = Form(DEFAULT_CHUNK_OVERLAP),
        max_bytes: int = Form(DEFAULT_MAX_BYTES),
        no_embed: bool = Form(False),
        docling_ocr: bool | None = Form(None),
        include_images: bool = Form(False),
        embedding_model: str | None = Form(None),
    ) -> IngestResponse:
        if max_bytes < 1:
            raise HTTPException(status_code=400, detail="max_bytes must be >= 1")
        chunk_cfg = ChunkConfig(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        docling_cfg = DoclingConfig.from_env(ocr=docling_ocr, include_images=include_images)

        slug = _sanitize_corpus_slug(corpus_name)
        target_dir = (srv_cfg.upload_dir / slug).resolve()
        upload_root = srv_cfg.upload_dir.resolve()
        try:
            target_dir.relative_to(upload_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid corpus_name") from exc

        pre_rejected: list[FileResult] = []
        written_any = False

        for upload in files:
            safe_name = _sanitize_upload_filename(upload.filename)
            if safe_name is None:
                pre_rejected.append(
                    FileResult(upload.filename or "<unnamed>", "rejected", "invalid filename")
                )
                continue
            if not is_supported_filename(safe_name, include_images=docling_cfg.include_images):
                pre_rejected.append(
                    FileResult(safe_name, "rejected", "unsupported file extension")
                )
                continue

            total_bytes = 0
            chunks: list[bytes] = []
            oversized = False
            while True:
                piece = upload.file.read(_UPLOAD_CHUNK_BYTES)
                if not piece:
                    break
                total_bytes += len(piece)
                if total_bytes > max_bytes:
                    oversized = True
                    break
                chunks.append(piece)

            if oversized:
                pre_rejected.append(
                    FileResult(safe_name, "rejected", f"file exceeds size limit (> {max_bytes} bytes)")
                )
                continue

            target_dir.mkdir(parents=True, exist_ok=True)
            dest = (target_dir / safe_name).resolve()
            dest.write_bytes(b"".join(chunks))
            written_any = True

        if not written_any and not target_dir.is_dir():
            counts = dict.fromkeys(OUTCOMES, 0)
            counts["rejected"] = len(pre_rejected)
            return IngestResponse(
                root=str(target_dir),
                run_id=0,
                counts=counts,
                total_passages=0,
                files=[
                    IngestFileOutcome(
                        source_path=r.source_path,
                        outcome=r.outcome,
                        reason=r.reason,
                        passages=r.passages,
                    )
                    for r in pre_rejected
                ],
            )

        store = store_fn()
        with ExitStack() as stack:
            embedder = None if no_embed else emb_fn(embedding_model)
            _close_if_supported(stack, embedder)
            d_client = docling_fn(docling_cfg)
            _close_if_supported(stack, d_client)
            report = ingest_directory(
                target_dir,
                db_path,
                chunk_store=store,
                embedder=embedder,
                config=chunk_cfg,
                max_bytes=max_bytes,
                docling_client=d_client,
                docling_config=docling_cfg,
                include_images=docling_cfg.include_images,
            )

        merged_results = [*report.results, *pre_rejected]
        counts = dict.fromkeys(OUTCOMES, 0)
        for item in merged_results:
            counts[item.outcome] += 1
        return IngestResponse(
            root=str(report.root),
            run_id=report.run_id,
            counts=counts,
            total_passages=report.total_passages,
            files=[
                IngestFileOutcome(
                    source_path=r.source_path,
                    outcome=r.outcome,
                    reason=r.reason,
                    passages=r.passages,
                )
                for r in merged_results
            ],
        )

    @app.post("/api/v1/search", response_model=SearchResponse)
    def search_endpoint(body: SearchRequest) -> SearchResponse:
        target_root = _resolve_target_root(db_path, body.corpus_id, body.root)
        store = store_fn()
        with ExitStack() as stack:
            embedder = emb_fn(body.embedding_model)
            _close_if_supported(stack, embedder)
            result = retrieve_chunks(
                body.query,
                db_path,
                chunk_store=store,
                embedder=embedder,
                root_path=target_root,
                k=body.k,
                min_score=body.min_score,
            )

        return SearchResponse(
            corpus_id=result.corpus.corpus_id,
            root_path=result.corpus.root_path,
            query=result.query,
            embedding_model=result.embedding_model,
            hits=[
                SearchHitItem(
                    chunk_id=h.chunk_id,
                    doc_id=h.doc_id,
                    source_path=h.source_path,
                    revision_id=h.revision_id,
                    ordinal=h.ordinal,
                    text=h.text,
                    start_char=h.start_char,
                    end_char=h.end_char,
                    start_line=h.start_line,
                    end_line=h.end_line,
                    start_page=h.start_page,
                    end_page=h.end_page,
                    parser=h.parser,
                    heading_path=list(h.heading_path),
                    score=h.score,
                )
                for h in result.hits
            ],
        )

    @app.post("/api/v1/ask", response_model=AskResponse)
    def ask_endpoint(body: AskRequest) -> AskResponse:
        target_root = _resolve_target_root(db_path, body.corpus_id, body.root)
        store = store_fn()
        with ExitStack() as stack:
            embedder = emb_fn(body.embedding_model)
            _close_if_supported(stack, embedder)
            llm = llm_fn(body.llm_model, body.temperature, body.max_tokens)
            _close_if_supported(stack, llm)

            # Reuse single retrieval pass so citation cards can also include excerpt text.
            retrieval = retrieve_chunks(
                body.question,
                db_path,
                chunk_store=store,
                embedder=embedder,
                root_path=target_root,
                k=body.k,
                min_score=body.min_score,
            )
            from rag.qa import answer_from_retrieval

            qa_res = answer_from_retrieval(retrieval, llm)
            hits_by_id = {h.chunk_id: h.text for h in retrieval.hits}

        return AskResponse(
            status=qa_res.status,
            question=qa_res.question,
            answer=qa_res.answer,
            citations=[
                CitationItem(
                    label=c.label,
                    chunk_id=c.chunk_id,
                    source_path=c.source_path,
                    revision_id=c.revision_id,
                    start_line=c.start_line,
                    end_line=c.end_line,
                    start_page=c.start_page,
                    end_page=c.end_page,
                    parser=c.parser,
                    heading_path=list(c.heading_path),
                    score=c.score,
                    text=hits_by_id.get(c.chunk_id),
                )
                for c in qa_res.citations
            ],
            corpus_id=qa_res.corpus.corpus_id,
            root_path=qa_res.corpus.root_path,
            embedding_model=qa_res.embedding_model,
            llm_model=qa_res.llm_model,
            retrieved_count=qa_res.retrieved_count,
            reason=qa_res.reason,
        )

    @app.post("/api/v1/eval")
    def eval_endpoint(body: EvalRequest) -> dict[str, Any]:
        dataset_path = Path(body.dataset_path)
        queries = load_dataset(dataset_path)
        manifest = None
        manifest_path = Path(body.manifest_path) if body.manifest_path else None
        if manifest_path is None:
            candidate = dataset_path.parent / "manifest.json"
            if candidate.is_file():
                manifest_path = candidate
        if manifest_path is not None:
            manifest = load_manifest(manifest_path)
        if body.verify_manifest:
            if manifest is None:
                raise BenchmarkError("verify_manifest=True requires manifest_path or a sibling manifest.json")
            verify_manifest(manifest, Path(body.papers_dir or "benchmarks/papers"))
        if manifest is not None:
            validate_dataset_against_manifest(queries, manifest)

        active_filters: dict[str, str] = {}
        if body.split and body.split != "all":
            active_filters["split"] = body.split
        if body.slice:
            active_filters["slice"] = body.slice
        if body.difficulty:
            active_filters["difficulty"] = body.difficulty
        if body.language:
            active_filters["language"] = body.language
        if active_filters or body.split == "all":
            queries = filter_queries(
                queries,
                split=body.split,
                slice_name=body.slice,
                difficulty=body.difficulty,
                language=body.language,
            )

        target_root = _resolve_target_root(db_path, body.corpus_id, body.root)
        store = store_fn()
        with ExitStack() as stack:
            embedder = emb_fn(body.embedding_model)
            _close_if_supported(stack, embedder)
            llm = None
            judge_llm = None
            if not body.retrieval_only:
                llm = llm_fn(body.llm_model, 0.0, None)
                _close_if_supported(stack, llm)
                if body.judge:
                    judge_llm = judge_fn(body.judge_model)
                    _close_if_supported(stack, judge_llm)

            report = evaluate_benchmark(
                queries,
                db_path,
                chunk_store=store,
                embedder=embedder,
                llm=llm,
                judge_llm=judge_llm,
                manifest=manifest,
                root_path=target_root,
                k=body.k,
                min_score=body.min_score,
                retrieval_only=body.retrieval_only,
                filters=active_filters,
            )
        return json.loads(format_report_json(report))

    return app
