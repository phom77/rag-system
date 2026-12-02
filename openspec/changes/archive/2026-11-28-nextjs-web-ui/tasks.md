# Tasks: Official Next.js Web UI (`nextjs-web-ui`)

## 1. Scaffold, Proxy, and Frontend Test Infrastructure

- [x] 1.1 Update root `.gitignore` for `frontend/node_modules/`, `frontend/.next/`, `frontend/coverage/`, and `frontend/test-results/`, initialize `frontend/package.json` (Next.js App Router, React 19, TypeScript, Tailwind CSS v4, Radix UI / Lucide, TanStack Query, `react-dropzone`, `react-markdown`, `remark-gfm`, `sonner`, Vitest, Testing Library, MSW, jsdom), and verify `npm install` succeeds cleanly in `frontend/`.
- [x] 1.2 Configure `frontend/next.config.mjs` with same-origin `/api/v1/:path*` proxy rewrites to `${RAG_BACKEND_URL:-http://127.0.0.1:8000}/api/v1/:path*` and `proxyTimeout`, add `frontend/tsconfig.json`, Tailwind/PostCSS config, and `frontend/vitest.config.mts` + `frontend/test-utils/` (`setup.ts`, `render.tsx`, MSW `server.ts` and default handlers), and verify `npx tsc --noEmit` and smoke Vitest run pass.

## 2. Typed `/api/v1` Client, Hooks, and Application Shell

- [x] 2.1 Implement `frontend/lib/api/types.ts`, `frontend/lib/api/client.ts` (structured `ApiError`, `AbortSignal` propagation, multipart `FormData` upload helper, `NEXT_PUBLIC_API_BASE_URL` override), `frontend/lib/api/queries.ts`, and `frontend/lib/api/mutations.ts`; add colocated Vitest + MSW tests covering `200`, `400`, `404`, `503`, and abort behavior and verify tests pass.
- [x] 2.2 Implement `frontend/components/ui/` accessible primitives, `frontend/app/layout.tsx`, `frontend/app/providers.tsx`, `frontend/contexts/corpus-context.tsx`, and `frontend/components/layout/` (`app-shell.tsx`, `health-badge.tsx`, `corpus-selector.tsx`) with keyboard navigation, empty-corpus guidance, and corpus-switch stale-state protection; add Vitest + MSW tests covering healthy/degraded health states, empty corpora, and late cross-corpus responses and verify tests pass.

## 3. Knowledge Ingestion, Document Inventory, and Chunk Inspector (`/knowledge`)

- [x] 3.1 Build `frontend/components/knowledge/` upload dropzone (`POST /api/v1/ingest/upload` with `corpus_name`, `no_embed`, and `docling_ocr` options) and directory ingest form (`POST /api/v1/ingest/directory`) with per-file outcome summary and `400`/`503` inline error handling; add Vitest + MSW tests covering upload, directory ingest, validation errors, and query cache invalidation and verify tests pass.
- [x] 3.2 Build paginated document inventory (`GET /api/v1/documents`), confirmed document deletion (`DELETE /api/v1/documents/{doc_id}`), inline chunk preview modal, AND dedicated `/chunks` Chunks Explorer screen (`GET /api/v1/documents/{doc_id}/chunks` with document selector, `?doc_id=` deep link, local search/filter, full span/heading/embedding metadata, and safely escaped untrusted chunk text); add Vitest + MSW tests covering pagination, delete confirmation, `/chunks` screen filtering/selection, and HTML escaping and verify tests pass.

## 4. Grounded Q&A (`/chat`), Search (`/search`), and Benchmark Evaluation (`/eval`)

- [x] 4.1 Build `/chat` (`frontend/app/chat/page.tsx` and `frontend/components/chat/`) supporting question submission (`POST /api/v1/ask`), `k`/`min_score` parameters, safe Markdown answer rendering (without raw HTML injection), explicit `no_answer` abstention banners, `503` dependency alerts, and clickable/keyboard-accessible Citation Inspector details; add Vitest + MSW tests covering `answered`, `no_answer`, `503`, XSS escaping, and request cancellation on corpus switch and verify tests pass.
- [x] 4.2 Build `/search` (`frontend/app/search/page.tsx` and `frontend/components/search/`) for direct retrieval inspection (`POST /api/v1/search`) and `/eval` (`frontend/app/eval/page.tsx` and `frontend/components/eval/`) for running benchmarks (`POST /api/v1/eval`) with aggregate/slice metrics, explicit `NOT MEASURED` indicators, and per-query trace breakdown; add colocated Vitest + MSW tests covering empty hits, `retrieval_only` `unmeasured_metrics`, and error handling and verify tests pass.

## 5. Documentation & Final Verification

- [x] 5.1 Document how to run the FastAPI backend (`rag serve`) and Next.js frontend (`cd frontend && npm run dev`) together in repository docs (`README.md` / quickstart notes) and verify all documented commands match package scripts.
- [x] 5.2 Run end-to-end static and automated verification: `npm test`, `npx tsc --noEmit`, and `npm run build` in `frontend/`, plus `.venv/bin/pytest -v` at the repo root, and manually smoke-verify the live UI against `rag serve` if local services (`opensearch`) are active.

## Workflow follow-up

- Review and archive `nextjs-web-ui` via `openspec archive` once implementation verification and review are complete.
