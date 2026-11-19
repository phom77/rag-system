import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { server } from "@/test-utils/msw/server";
import {
  ApiError,
  askQuestion,
  deleteDocument,
  fetchCorpora,
  fetchDocumentChunks,
  fetchDocuments,
  fetchHealth,
  getApiBaseUrl,
  ingestDirectory,
  runEvaluation,
  searchChunks,
  uploadFiles,
} from "./client";

describe("api/client", () => {
  const originalBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;

  afterEach(() => {
    if (originalBaseUrl === undefined) {
      delete process.env.NEXT_PUBLIC_API_BASE_URL;
    } else {
      process.env.NEXT_PUBLIC_API_BASE_URL = originalBaseUrl;
    }
  });

  it("supports NEXT_PUBLIC_API_BASE_URL override without trailing slash", () => {
    expect(getApiBaseUrl()).toBe("");
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8000/";
    expect(getApiBaseUrl()).toBe("http://127.0.0.1:8000");
  });

  it("fetches typed endpoints on 200 responses", async () => {
    const health = await fetchHealth();
    expect(health.status).toBe("ok");

    const corpora = await fetchCorpora();
    expect(corpora).toHaveLength(2);

    const docs = await fetchDocuments({
      corpus_id: "corpus-alpha",
      limit: 1,
      offset: 0,
    });
    expect(docs.total).toBe(2);
    expect(docs.items).toHaveLength(1);

    const chunks = await fetchDocumentChunks("doc-1");
    expect(chunks.chunks).toHaveLength(2);

    const deleted = await deleteDocument("doc-1");
    expect(deleted.status).toBe("removed");

    const dirRes = await ingestDirectory({ directory: "/tmp/docs" });
    expect(dirRes.counts.ingested).toBe(1);

    const searchRes = await searchChunks({ query: "attention" });
    expect(searchRes.hits).toHaveLength(1);

    const askRes = await askQuestion({ question: "What is attention?" });
    expect(askRes.status).toBe("answered");

    const evalRes = await runEvaluation({ retrieval_only: true });
    expect(evalRes.retrieval_only).toBe(true);
  });

  it("parses FastAPI detail strings on 400, 404, and 503 errors into ApiError", async () => {
    server.use(
      http.get("/api/v1/documents/missing/chunks", () =>
        HttpResponse.json({ detail: "document not found" }, { status: 404 }),
      ),
      http.post("/api/v1/search", () =>
        HttpResponse.json({ detail: "query must not be blank" }, { status: 400 }),
      ),
      http.post("/api/v1/ask", () =>
        HttpResponse.json({ detail: "OpenSearch unavailable" }, { status: 503 }),
      ),
    );

    await expect(fetchDocumentChunks("missing")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      detail: "document not found",
    });

    await expect(searchChunks({ query: "  " })).rejects.toMatchObject({
      name: "ApiError",
      status: 400,
      detail: "query must not be blank",
    });

    await expect(askQuestion({ question: "hi" })).rejects.toBeInstanceOf(
      ApiError,
    );
  });

  it("sends multipart FormData without manual Content-Type override", async () => {
    let seenContentType = "";
    let seenBody = "";
    server.use(
      http.post("/api/v1/ingest/upload", async ({ request }) => {
        seenContentType = request.headers.get("content-type") ?? "";
        seenBody = await request.text();
        return HttpResponse.json({
          root: "/data/uploads/lab",
          run_id: 9,
          counts: { ingested: 1 },
          total_passages: 2,
          files: [{ source_path: "sample.md", outcome: "ingested", passages: 2 }],
        });
      }),
    );

    const file = new File(["# Hello"], "sample.md", { type: "text/markdown" });
    const res = await uploadFiles({
      files: [file],
      corpus_name: "lab",
      no_embed: true,
    });

    expect(seenContentType).toContain("multipart/form-data");
    expect(seenBody).toContain('name="corpus_name"');
    expect(seenBody).toContain("lab");
    expect(seenBody).toContain('name="no_embed"');
    expect(seenBody).toContain("true");
    expect(seenBody).toContain('filename="sample.md"');
    expect(res.run_id).toBe(9);
  });

  it("propagates AbortSignal and rejects with AbortError when aborted", async () => {
    server.use(
      http.post("/api/v1/search", async ({ request }) => {
        await new Promise((resolve) => setTimeout(resolve, 100));
        if (request.signal.aborted) {
          return HttpResponse.json({ detail: "aborted" }, { status: 499 });
        }
        return HttpResponse.json({
          corpus_id: "c1",
          root_path: "/p",
          query: "q",
          embedding_model: "m",
          hits: [],
        });
      }),
    );

    const controller = new AbortController();
    const promise = searchChunks({ query: "slow" }, controller.signal);
    controller.abort();

    await expect(promise).rejects.toThrow();
  });
});
