# Testing strategy

Active verification stack: Python `pytest` (with in-memory OpenSearch fakes and `httpx.MockTransport` mocks, plus optional live Docker OpenSearch integration via `RAG_RUN_OPENSEARCH_IT=1`), `ruff` linting, frontend `vitest` + MSW + React Testing Library, `tsc --noEmit`, `eslint .`, `next build`, and GitHub Actions CI (`.github/workflows/ci.yml`).

| If the change affects | Evidence needed |
| --- | --- |
| Local rules or state transitions | Valid cases, edge cases, and significant regressions. |
| A contract between components | Consumer compatibility, formats, failures, and permissions through the actual entry point. |
| Persistence or ingestion | Replay, update, deletion, reindexing, partial failure, existing data, and restore where applicable. |
| A user journey or UI | Representative flows, error states, and accessibility against agreed standards. |
| Authorization boundaries or prompt injection | Controlled fixtures that verify data stays within scope and unauthorized instructions cannot execute. |
| Retrieval or answer quality | Baseline and candidate runs under the [evaluation plan](../rag/evaluation-plan.md). |

Define test data, usage permissions, and how to clean up test state. Fixtures can support isolated tests. Record any external behavior or integration that remains unverified. [Quality gates](quality-gates.md)
