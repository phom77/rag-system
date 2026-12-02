# Proposal: Official Next.js Web UI (`nextjs-web-ui`)

## Why

With the FastAPI `/api/v1` service layer now merged on `main`, testing and operating the RAG pipeline still relies on CLI invocations or raw HTTP requests, which makes multi-document inspection, citation verification, and benchmark diagnostics slow and error-prone. Building an official, reusable React/Next.js frontend modeled on OpenRAG's `frontend/` architecture provides an interactive, maintainable workspace for grounded Q&A, document ingestion, semantic search inspection, and benchmark evaluation.

## What Changes

- Introduce a new `frontend/` application built with **Next.js App Router, React 19, TypeScript, Tailwind CSS v4, shadcn/ui (Radix primitives + Lucide icons), and TanStack Query**.
- Configure a Next.js same-origin rewrite proxy (`/api/v1/:path*` -> `${RAG_BACKEND_URL:-http://127.0.0.1:8000}/api/v1/:path*`) so browser requests avoid cross-origin friction while remaining configurable via `NEXT_PUBLIC_API_BASE_URL` when deployed separately.
- Implement a persistent application shell with live dependency health visibility (`GET /api/v1/health`), active corpus selection (`GET /api/v1/corpora`), keyboard-accessible navigation, and explicit loading, empty, error, and dependency-unavailable states.
- Add five primary workspace views wired to `/api/v1`:
  - **Grounded Q&A (`/chat`)**: Question submission (`POST /api/v1/ask`), `k` and `min_score` retrieval controls, safe Markdown answer rendering, distinct `no_answer` abstention banners, and clickable inline/list citation chips opening a verified chunk-excerpt inspector panel.
  - **Knowledge & Documents (`/knowledge`)**: Drag-and-drop file upload (`POST /api/v1/ingest/upload`) and local directory ingest (`POST /api/v1/ingest/directory`) with `no_embed` and Docling OCR options, paginated document table (`GET /api/v1/documents`), confirmed document removal (`DELETE /api/v1/documents/{doc_id}`), quick chunk inspection, and deep links into `/chunks`.
  - **Chunks Explorer (`/chunks`)**: Dedicated screen to select any document in the active corpus (or jump directly via `?doc_id=...`), filter chunks client-side by text/heading/page, and inspect full ordered chunks (`GET /api/v1/documents/{doc_id}/chunks`) with spans, parser, embedding dimensions, and full text.
  - **Semantic Search (`/search`)**: Direct vector retrieval workbench (`POST /api/v1/search`) displaying ranked chunks, similarity scores, page/line/heading provenance, and full chunk preview.
  - **Benchmark Evaluation (`/eval`)**: Interactive evaluation runner (`POST /api/v1/eval`) displaying overall and per-slice metrics (`Recall@k`, `nDCG@k`, `Coverage`, `Abstention`), explicit `NOT MEASURED` labels for unconfigured judge/LLM metrics, and per-query trace inspection.
- Add unit and component integration testing infrastructure in `frontend/` using **Vitest, React Testing Library, jsdom, and Mock Service Worker (MSW)**.
- Update repository `.gitignore` and root documentation/scripts as needed for `frontend/node_modules`, `frontend/.next`, and local dev startup alongside `rag serve`.

### Non-Goals / Exclusions (Deferred Unless Explicitly Requested)

- User authentication, RBAC, multi-tenant ACLs, or login flows (the current backend runs single-user local mode).
- Real-time SSE/WebSocket token streaming (`POST /api/v1/ask` currently returns JSON responses; streaming requires a separate backend contract change).
- Full-stack browser E2E automation via Playwright (Vitest + MSW covers frontend unit/integration behavior against the `/api/v1` contract).
- Containerizing `frontend/` in `docker-compose.yml` or switching backend API schemas (**no breaking API changes**).

## Capabilities

### New Capabilities

- `web-ui`: Official Next.js/React web interface providing health monitoring, corpus scoping, grounded Q&A with clickable citation provenance, knowledge ingestion/document/chunk management, semantic search inspection, and benchmark evaluation views over `/api/v1`.

### Modified Capabilities

<!-- None: the existing FastAPI `/api/v1` contract remains unchanged. -->

## Impact

- **New Directory**: `frontend/` (Next.js App Router source, typed `/api/v1` client and TanStack Query hooks, UI components, and colocated `*.test.ts(x)` Vitest + MSW tests).
- **Backend API (`/home/dkhanh/Data/Projects/RAG/src/rag/api.py`)**: Consumed read/write via `/api/v1`; **no breaking changes** required.
- **Dependencies**: Adds Node/npm frontend runtime & dev dependencies in `frontend/package.json` (executed locally with Node `v22.23.1` / npm `10.9.8`); **requires user review/approval of this change before running `npm install` or writing `frontend/` files**.
- **Repository Config**: Updates `.gitignore` to ignore `frontend/node_modules/`, `frontend/.next/`, and coverage/test output artifacts.
