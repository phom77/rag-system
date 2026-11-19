# Design: Official Next.js Web UI (`nextjs-web-ui`)

## Context

- See [proposal.md](file:///home/dkhanh/Data/Projects/RAG/openspec/changes/nextjs-web-ui/proposal.md) for motivation and capability scope.
- Backend API ([src/rag/api.py](file:///home/dkhanh/Data/Projects/RAG/src/rag/api.py)) runs via `rag serve` (default `http://127.0.0.1:8000`) and exposes typed JSON endpoints under `/api/v1/*`:
  - `GET /api/v1/health`, `GET /api/v1/corpora`
  - `GET /api/v1/documents`, `GET /api/v1/documents/{doc_id}/chunks`, `DELETE /api/v1/documents/{doc_id}`
  - `POST /api/v1/ingest/directory`, `POST /api/v1/ingest/upload`
  - `POST /api/v1/search`, `POST /api/v1/ask`, `POST /api/v1/eval`
- OpenRAG's frontend ([openrag/frontend](file:///home/dkhanh/Data/Projects/openrag/frontend)) demonstrates the approved reference architecture: Next.js App Router + React 19 + TypeScript + Tailwind CSS v4 + Radix/shadcn primitives + TanStack Query + Vitest/Testing Library/MSW.
- Repository rules ([rules/frontend.md](file:///home/dkhanh/Data/Projects/RAG/rules/frontend.md), [rules/ux-ui.md](file:///home/dkhanh/Data/Projects/RAG/rules/ux-ui.md), [rules/api.md](file:///home/dkhanh/Data/Projects/RAG/rules/api.md), [rules/testing.md](file:///home/dkhanh/Data/Projects/RAG/rules/testing.md)) require strict handling of loading/empty/error/no-answer states, stale-response protection across corpus switches, safe rendering of untrusted corpus/LLM content, and accessible UI behavior.

## Goals / Non-Goals

**Goals:**
- Provide a clean, modular Next.js App Router frontend in `frontend/` that separates API contract types, fetch/query hooks, shared workspace shell, and route-level UI views.
- Mirror OpenRAG's maintainable conventions (App Router, Tailwind CSS v4, Radix-backed accessible primitives, TanStack Query, colocated Vitest + MSW tests) while staying minimal and purpose-built for this repository's single-user local RAG backend (no unnecessary OpenRAG auth/RBAC/IBM branding baggage).
- Guarantee zero stale cross-corpus reads via corpus-scoped React Query keys, request `AbortSignal` cancellation, and explicit state reset on corpus selection changes.
- Verify every component and API client branch deterministically using Vitest + React Testing Library + MSW without requiring live OpenSearch/LLM processes during frontend unit runs.

**Non-Goals:**
- Multi-tenant auth/RBAC login flows or OAuth proxies.
- Server-Sent Events (SSE) token streaming (deferred until `/api/v1/ask` supports streaming).
- Playwright browser E2E suite (out of scope for this change; Vitest + MSW verifies component/contract integration).

## Decisions

### 1. Project Placement & Tooling Stack (`frontend/`)
- **Decision:** Create `frontend/` at the repository root using Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS v4, Radix UI / shadcn-style UI primitives, `lucide-react`, `@tanstack/react-query`, `react-dropzone`, `react-markdown` + `remark-gfm`, and `sonner`.
- **Rationale:** Matches OpenRAG's reference stack and the user's explicit request for a production-grade, reusable React/Next.js codebase while keeping dependencies focused on actual `/api/v1` features.
- **Alternative Considered:** Embedding raw HTML/JS inside FastAPI templates (`Jinja2`/HTMX). Rejected because the user explicitly requested a reusable React + Next.js codebase matching OpenRAG.

### 2. Same-Origin Next.js Proxy Rewrite + Optional Override
- **Decision:** Configure `next.config.mjs` with a `rewrites()` rule forwarding `/api/v1/:path*` to `${RAG_BACKEND_URL:-http://127.0.0.1:8000}/api/v1/:path*` (plus increased `proxyTimeout` for long ingest/eval runs), and build client requests in `frontend/lib/api/client.ts` using `process.env.NEXT_PUBLIC_API_BASE_URL ?? ""` so browser code fetches relative `/api/v1/...` paths by default.
- **Rationale:** Eliminates browser CORS issues across ports (`3000` -> `8000`), mirrors OpenRAG's proxy architecture, supports long-running PDF/Docling ingestion or LLM evaluation requests cleanly, and makes MSW HTTP interception (`http.get("/api/v1/...")`) identical between Vitest tests and browser runtime.
- **Alternative Considered:** Direct cross-origin fetches to `http://127.0.0.1:8000`. Works via FastAPI CORS, but breaks easily behind reverse proxies or non-localhost hosts and complicates relative-URL testing.

### 3. Directory Layout & Modular Boundaries
- **Decision:** Organize `frontend/` cleanly by concern:
  - `app/`: App Router layout (`layout.tsx`, `providers.tsx`), root redirect (`page.tsx` -> `/chat`), and five workspace routes:
    - `app/chat/page.tsx` (Grounded Q&A + citation drawer)
    - `app/knowledge/page.tsx` (Upload dropzone, directory ingest, document table, inline chunk modal + link to `/chunks`)
    - `app/chunks/page.tsx` (Dedicated Chunks Explorer screen with document picker, `?doc_id=` deep linking, local filter, and full chunk spans/metadata view)
    - `app/search/page.tsx` (Semantic search workbench)
    - `app/eval/page.tsx` (Benchmark evaluation runner & report explorer)
  - `components/ui/`: Accessible reusable UI primitives (Button, Badge, Card, Dialog/Sheet, Input, Select, Table, Alert, Tabs) with Radix/ARIA semantics.
  - `components/layout/`: Persistent App Shell (`app-shell.tsx`), navigation tabs/sidebar, dependency `health-badge.tsx`, and global `corpus-selector.tsx`.
  - `components/chat/`, `components/knowledge/`, `components/chunks/`, `components/search/`, `components/eval/`: Feature-specific view components.
  - `lib/api/`:
    - `types.ts`: TypeScript interfaces mirroring FastAPI Pydantic schemas in [src/rag/api.py](file:///home/dkhanh/Data/Projects/RAG/src/rag/api.py).
    - `client.ts`: Typed `fetch` wrapper parsing FastAPI `{"detail": ...}` errors into structured `ApiError` instances with HTTP status code, supporting `AbortSignal` and `FormData` multipart uploads (without manually forcing `Content-Type` header on multipart requests so browsers set the boundary).
    - `queries.ts` & `mutations.ts`: TanStack Query hooks with deterministic corpus-scoped cache keys (`["documents", corpusId, limit, offset]`, `["chunks", docId]`, `["health"]`, `["corpora"]`) and automatic query invalidation after upload/ingest/delete mutations.
  - `contexts/corpus-context.tsx`: Client context holding `selectedCorpusId` (defaulting to first available corpus or empty when none exist) and version/reset epoch so workspace views discard stale local state on corpus switch.
  - `test-utils/`: Shared Vitest setup (`setup.ts`), `renderWithProviders` (`render.tsx` creating a fresh `QueryClient` per test with `retry: false`), and MSW handlers/fixtures matching `ApiResponse` contracts.

### 4. Stale-Response Protection & Async Cancellation
- **Decision:** Pass `signal` from TanStack Query `queryFn` into `fetch`, pass explicit `AbortController` signals for imperative search/ask/eval submissions (cancelling any previous in-flight request if a user resubmits or switches corpus), and key local component state on `selectedCorpusId` (or reset state synchronously when `selectedCorpusId` changes).
- **Rationale:** Satisfies [rules/frontend.md](file:///home/dkhanh/Data/Projects/RAG/rules/frontend.md) so slow responses from corpus A or a previous query never overwrite corpus B or a newer query's UI state.

### 5. Safe Rendering of Untrusted Content
- **Decision:** Render retrieved document chunks, filenames, headings, and source paths purely as React text nodes (auto-escaped). Render generated answers with `react-markdown` + `remark-gfm` **without** `rehype-raw` or `dangerouslySetInnerHTML`, disallowing `javascript:` link protocols via safe URL validation.
- **Rationale:** Corpus PDFs/Markdown and LLM generations are untrusted inputs ([AGENTS.md](file:///home/dkhanh/Data/Projects/RAG/AGENTS.md), [rules/frontend.md](file:///home/dkhanh/Data/Projects/RAG/rules/frontend.md)); omitting raw HTML plugins completely prevents XSS from malicious corpus text.

### 6. Accessibility & Error Semantics
- **Decision:**
  - Use semantic buttons/links/dialogs (Radix Dialog/Sheet for Citation Inspector and Chunk Inspector, `aria-live="polite"` / `role="alert"` for async status & errors, explicit `<label>` elements on all form controls).
  - Model `AskResponse.status === "no_answer"` distinctly from HTTP `4xx/5xx` errors and `hits.length === 0`, fulfilling [rules/ux-ui.md](file:///home/dkhanh/Data/Projects/RAG/rules/ux-ui.md).
  - Parse numeric inputs cleanly in forms (`k`, `min_score`) and preserve user input on validation (`400`) or dependency (`503`) failures.

## Risks / Trade-offs

- **[Risk] Long-running Docling ingestion or LLM evaluation requests time out at the Next.js rewrite proxy.**
  → **Mitigation:** Configure `experimental.proxyTimeout` in `next.config.mjs` (e.g., `300000` ms) and display clear pending status + backend error guidance if a timeout occurs.
- **[Risk] Schema drift between Python Pydantic models (`src/rag/api.py`) and TypeScript types (`frontend/lib/api/types.ts`).**
  → **Mitigation:** Mirror every FastAPI response/request model field-for-field in `types.ts`, test MSW fixtures against exact `src/rag/api.py` JSON shapes, and keep a checklist item verifying all 10 endpoints.
- **[Risk] Existing Python tests (`pytest`) vs Node/Vitest tests stay disconnected.**
  → **Mitigation:** Keep `frontend/` self-contained with `npm test` (Vitest) and `npm run build` / `npx tsc --noEmit`, and update root developer docs so both `rag serve` and `npm run dev` have documented verification steps.
- **[Risk] Installing Node dependencies modifies workspace state.**
  → **Mitigation:** Do not create `frontend/` or run `npm install` until the user approves `nextjs-web-ui` for `/openspec-apply-change`; keep `frontend/node_modules/` and `frontend/.next/` ignored in `.gitignore`.
