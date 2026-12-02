import { http, HttpResponse } from "msw";
import {
  healthyResponse,
  sampleAskAnswered,
  sampleChunksDoc1,
  sampleCorpora,
  sampleDocumentsAlpha,
  sampleDocumentsBeta,
  sampleEvalRetrievalOnlyReport,
  sampleGDriveFolders,
  sampleGDriveIngestResponse,
  sampleGDriveStatusConnected,
  sampleIngestResponse,
  sampleSearchResponse,
} from "../fixtures";

export const defaultHandlers = [
  http.get("/api/v1/health", () => HttpResponse.json(healthyResponse)),

  http.get("/api/v1/corpora", () => HttpResponse.json(sampleCorpora)),

  http.get("/api/v1/documents", ({ request }) => {
    const url = new URL(request.url);
    const corpusId = url.searchParams.get("corpus_id");
    const limit = Number(url.searchParams.get("limit") ?? "50");
    const offset = Number(url.searchParams.get("offset") ?? "0");
    const pool =
      corpusId === "corpus-beta"
        ? sampleDocumentsBeta
        : corpusId === "corpus-alpha"
          ? sampleDocumentsAlpha
          : [...sampleDocumentsAlpha, ...sampleDocumentsBeta];
    return HttpResponse.json({
      total: pool.length,
      limit,
      offset,
      items: pool.slice(offset, offset + limit),
    });
  }),

  http.get("/api/v1/documents/:docId/chunks", ({ params }) => {
    const docId = String(params.docId);
    const doc =
      [...sampleDocumentsAlpha, ...sampleDocumentsBeta].find(
        (item) => item.doc_id === docId,
      ) ?? sampleDocumentsAlpha[0];
    return HttpResponse.json({
      document: doc,
      chunks: sampleChunksDoc1,
    });
  }),

  http.delete("/api/v1/documents/:docId", ({ params }) =>
    HttpResponse.json({
      doc_id: String(params.docId),
      source_path: "attention.pdf",
      status: "removed",
    }),
  ),

  http.post("/api/v1/ingest/upload", () =>
    HttpResponse.json(sampleIngestResponse),
  ),

  http.post("/api/v1/ingest/directory", () =>
    HttpResponse.json(sampleIngestResponse),
  ),

  http.post("/api/v1/search", () => HttpResponse.json(sampleSearchResponse)),

  http.post("/api/v1/ask", () => HttpResponse.json(sampleAskAnswered)),

  http.post("/api/v1/eval", () =>
    HttpResponse.json(sampleEvalRetrievalOnlyReport),
  ),

  http.get("/api/v1/connectors/gdrive/auth/status", () =>
    HttpResponse.json(sampleGDriveStatusConnected),
  ),

  http.post("/api/v1/connectors/gdrive/auth/start", () =>
    HttpResponse.json({
      auth_url: "https://accounts.google.com/o/oauth2/v2/auth?state=test-state",
      state: "test-state",
    }),
  ),

  http.post("/api/v1/connectors/gdrive/auth/disconnect", () =>
    HttpResponse.json({ disconnected: true }),
  ),

  http.get("/api/v1/connectors/gdrive/folders", () =>
    HttpResponse.json({
      items: sampleGDriveFolders,
      next_page_token: null,
    }),
  ),

  http.post("/api/v1/ingest/gdrive", () =>
    HttpResponse.json(sampleGDriveIngestResponse),
  ),
];
