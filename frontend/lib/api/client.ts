import type {
  AskRequest,
  AskResponse,
  CorpusItem,
  DeleteDocumentResponse,
  DocumentChunksResponse,
  DocumentsPageResponse,
  EvalReport,
  EvalRequest,
  GoogleDriveAuthStartResponse,
  GoogleDriveAuthStatus,
  GoogleDriveDisconnectResponse,
  GoogleDriveFoldersResponse,
  HealthResponse,
  IngestDirectoryRequest,
  IngestGoogleDriveRequest,
  IngestResponse,
  SearchRequest,
  SearchResponse,
  UploadFilesParams,
} from "./types";

/** Structured HTTP/network error surfaced from the FastAPI `/api/v1` service. */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
  return raw.replace(/\/+$/, "");
}

function buildUrl(path: string): string {
  return `${getApiBaseUrl()}${path}`;
}

async function parseErrorDetail(response: Response): Promise<string> {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    try {
      const data = (await response.json()) as { detail?: unknown; message?: unknown };
      if (typeof data.detail === "string" && data.detail.trim().length > 0) {
        return data.detail;
      }
      if (Array.isArray(data.detail)) {
        return data.detail
          .map((item) => {
            if (typeof item === "string") return item;
            if (item && typeof item === "object" && "msg" in item) {
              return String((item as { msg: unknown }).msg);
            }
            return JSON.stringify(item);
          })
          .join("; ");
      }
      if (typeof data.message === "string" && data.message.trim().length > 0) {
        return data.message;
      }
    } catch {
      // Fallback to status text below when body is malformed JSON.
    }
  }
  try {
    const text = await response.text();
    if (text.trim().length > 0) {
      return text;
    }
  } catch {
    // Ignore body read failures.
  }
  return response.statusText || `Request failed with HTTP ${response.status}`;
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildUrl(path), init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    const message = error instanceof Error ? error.message : "Network error reaching backend";
    throw new ApiError(0, message);
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/v1/health", { signal });
}

export function fetchCorpora(signal?: AbortSignal): Promise<CorpusItem[]> {
  return requestJson<CorpusItem[]>("/api/v1/corpora", { signal });
}

export interface ListDocumentsParams {
  corpus_id?: string | null;
  limit?: number;
  offset?: number;
}

export function fetchDocuments(
  params: ListDocumentsParams = {},
  signal?: AbortSignal,
): Promise<DocumentsPageResponse> {
  const search = new URLSearchParams();
  if (params.corpus_id) search.set("corpus_id", params.corpus_id);
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  if (params.offset !== undefined) search.set("offset", String(params.offset));
  const qs = search.toString();
  return requestJson<DocumentsPageResponse>(
    qs ? `/api/v1/documents?${qs}` : "/api/v1/documents",
    { signal },
  );
}

export function fetchDocumentChunks(
  docId: string,
  signal?: AbortSignal,
): Promise<DocumentChunksResponse> {
  return requestJson<DocumentChunksResponse>(
    `/api/v1/documents/${encodeURIComponent(docId)}/chunks`,
    { signal },
  );
}

export function deleteDocument(
  docId: string,
  signal?: AbortSignal,
): Promise<DeleteDocumentResponse> {
  return requestJson<DeleteDocumentResponse>(
    `/api/v1/documents/${encodeURIComponent(docId)}`,
    { method: "DELETE", signal },
  );
}

export function ingestDirectory(
  body: IngestDirectoryRequest,
  signal?: AbortSignal,
): Promise<IngestResponse> {
  return requestJson<IngestResponse>("/api/v1/ingest/directory", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export function uploadFiles(
  params: UploadFilesParams,
  signal?: AbortSignal,
): Promise<IngestResponse> {
  const form = new FormData();
  for (const file of params.files) {
    form.append("files", file);
  }
  if (params.corpus_name !== undefined) {
    form.append("corpus_name", params.corpus_name);
  }
  if (params.chunk_size !== undefined) {
    form.append("chunk_size", String(params.chunk_size));
  }
  if (params.chunk_overlap !== undefined) {
    form.append("chunk_overlap", String(params.chunk_overlap));
  }
  if (params.max_bytes !== undefined) {
    form.append("max_bytes", String(params.max_bytes));
  }
  if (params.no_embed !== undefined) {
    form.append("no_embed", String(params.no_embed));
  }
  if (params.docling_ocr !== undefined && params.docling_ocr !== null) {
    form.append("docling_ocr", String(params.docling_ocr));
  }
  if (params.include_images !== undefined) {
    form.append("include_images", String(params.include_images));
  }
  if (params.embedding_model) {
    form.append("embedding_model", params.embedding_model);
  }

  return requestJson<IngestResponse>("/api/v1/ingest/upload", {
    method: "POST",
    body: form,
    signal,
  });
}

export function searchChunks(
  body: SearchRequest,
  signal?: AbortSignal,
): Promise<SearchResponse> {
  return requestJson<SearchResponse>("/api/v1/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export function askQuestion(
  body: AskRequest,
  signal?: AbortSignal,
): Promise<AskResponse> {
  return requestJson<AskResponse>("/api/v1/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export function runEvaluation(
  body: EvalRequest,
  signal?: AbortSignal,
): Promise<EvalReport> {
  return requestJson<EvalReport>("/api/v1/eval", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export function fetchGDriveAuthStatus(
  signal?: AbortSignal,
): Promise<GoogleDriveAuthStatus> {
  return requestJson<GoogleDriveAuthStatus>(
    "/api/v1/connectors/gdrive/auth/status",
    { signal },
  );
}

export function startGDriveAuth(
  signal?: AbortSignal,
): Promise<GoogleDriveAuthStartResponse> {
  return requestJson<GoogleDriveAuthStartResponse>(
    "/api/v1/connectors/gdrive/auth/start",
    { method: "POST", signal },
  );
}

export function disconnectGDrive(
  signal?: AbortSignal,
): Promise<GoogleDriveDisconnectResponse> {
  return requestJson<GoogleDriveDisconnectResponse>(
    "/api/v1/connectors/gdrive/auth/disconnect",
    { method: "POST", signal },
  );
}

export interface ListGDriveFoldersParams {
  parent_id?: string | null;
  query?: string | null;
  page_token?: string | null;
}

export function fetchGDriveFolders(
  params: ListGDriveFoldersParams = {},
  signal?: AbortSignal,
): Promise<GoogleDriveFoldersResponse> {
  const search = new URLSearchParams();
  if (params.parent_id) search.set("parent_id", params.parent_id);
  if (params.query) search.set("query", params.query);
  if (params.page_token) search.set("page_token", params.page_token);
  const qs = search.toString();
  return requestJson<GoogleDriveFoldersResponse>(
    qs
      ? `/api/v1/connectors/gdrive/folders?${qs}`
      : "/api/v1/connectors/gdrive/folders",
    { signal },
  );
}

export function ingestGDriveFolder(
  body: IngestGoogleDriveRequest,
  signal?: AbortSignal,
): Promise<IngestResponse> {
  return requestJson<IngestResponse>("/api/v1/ingest/gdrive", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}
