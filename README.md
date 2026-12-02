# RAG repository

This repository supports product discovery and development through approved RAG changes. Read [AGENTS.md](AGENTS.md) for the shared contract and task-specific rules. See [coding agent compatibility](docs/agent-compatibility.md) to check how your client loads the instructions.

## Multi-format ingestion with OpenSearch chunks & embeddings

Requires Python 3.12 or 3.13 (some dependencies lack prebuilt wheels on Python 3.15) and Docker with Docker Compose.

### Setup

1. Create the virtual environment and install dependencies:

```bash
python3.13 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

2. Create `.env` from `.env.example` (never commit `.env`):

```bash
cp .env.example .env
```

Set a strong `OPENSEARCH_PASSWORD` (8+ characters with upper, lower, digit, and symbol), configure `RAG_EMBEDDING_BASE_URL` + `RAG_EMBEDDING_API_KEY`, and set `RAG_LLM_MODEL` (plus `RAG_LLM_BASE_URL` / `RAG_LLM_API_KEY` if separate from the embedding proxy).

3. Start the local Docker OpenSearch node (HTTPS on `127.0.0.1:9200`):

```bash
docker compose up -d opensearch
```

Wait until the container reports `healthy` (`docker compose ps`).

4. *(Optional, needed only for PDF/Office/HTML/image ingestion)* Start `docling-serve` on `http://127.0.0.1:5001`:

```bash
docker compose up -d docling-serve
```

Plain-text files (`.md`, `.markdown`, `.txt`) are processed directly in Python without `docling-serve`.

### Usage

Ingest supported files recursively from a directory (`.md`, `.markdown`, `.txt` locally; `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.csv`, `.html`, `.adoc`, etc. via `docling-serve`; add `--include-images` for `.png`/`.jpg`/`.tiff`/`.bmp`/`.webp`), embed each chunk via `RAG_EMBEDDING_BASE_URL`, store chunks + vectors in OpenSearch (`rag_chunks`), and persist metadata/run history in SQLite (`data/rag.sqlite3`):

```bash
.venv/bin/rag ingest tests/fixtures/sample_corpus --db data/rag.sqlite3
```

To verify chunk storage in OpenSearch without calling the remote embedding endpoint yet, pass `--no-embed`:

```bash
.venv/bin/rag ingest tests/fixtures/sample_corpus --db data/rag.sqlite3 --no-embed
```

Common options:

- `--chunk-size` (default `1000`): maximum passage length in characters.
- `--chunk-overlap` (default `150`): overlap between consecutive passages in characters.
- `--max-bytes` (default `10485760`): maximum file size in bytes (10 MiB).
- `--opensearch-url` / `--opensearch-index`: override `OPENSEARCH_URL` / `OPENSEARCH_INDEX_NAME`.
- `--embedding-url` / `--embedding-model` / `--embedding-batch-size`: override embedding endpoint settings.
- `--docling-url` / `--docling-ocr` / `--docling-ocr-lang` / `--include-images`: configure `docling-serve` extraction.

Inspect the current passages of an ingested file (read from OpenSearch):

```bash
.venv/bin/rag show huong-dan-van-hanh.md --db data/rag.sqlite3
```

Search top-k matching passages in OpenSearch (requires `RAG_EMBEDDING_BASE_URL`):

```bash
.venv/bin/rag search "quy trình vận hành" --db data/rag.sqlite3 --k 5
```

Ask a grounded question from the terminal (one-shot or interactive loop):

```bash
# One-shot prompt with verified source citations
.venv/bin/rag ask "Hệ thống nhận định dạng tài liệu nào?" --db data/rag.sqlite3

# Interactive prompt session (type /exit or Ctrl+D to quit)
.venv/bin/rag ask --db data/rag.sqlite3
.venv/bin/rag chat --db data/rag.sqlite3
```

Each prompt retrieves scoped current passages independently (single-turn), validates citations against the retrieved candidate set, and prints `[No answer]` if evidence is insufficient. Use `--root` to select a corpus when multiple corpora exist in SQLite, and `--llm-url` / `--llm-model` to override `.env` settings.

Evaluate retrieval and grounded Q&A quality against a versioned scientific paper benchmark (`benchmarks/README.md`):

```bash
# 1. Place PDFs in benchmarks/papers/ and update benchmarks/manifest.json + benchmarks/dataset.jsonl
# 2. Ingest papers
.venv/bin/rag ingest benchmarks/papers --db data/rag.sqlite3

# 3. Run retrieval-only benchmark
.venv/bin/rag eval --dataset benchmarks/dataset.jsonl --verify-manifest --retrieval-only --db data/rag.sqlite3 --root benchmarks/papers

# 4. Run full Q&A evaluation (add --judge to score groundedness with an LLM judge)
.venv/bin/rag eval --dataset benchmarks/dataset.jsonl --verify-manifest --db data/rag.sqlite3 --root benchmarks/papers --out-json benchmarks/reports/baseline.json --out-md benchmarks/reports/baseline.md
```

Run the entire system in Docker Compose (`opensearch`, `docling-serve`, `backend` on `:8000`, and `frontend` on `:3000`; add `--profile tools` for OpenSearch Dashboards on `:5601`):

```bash
docker compose up -d --build
```

Note: When running inside Docker, `docker-compose.yml` automatically wires `backend` to `https://opensearch:9200` and `http://docling-serve:5001`, and maps `host.docker.internal` if your `.env` embedding/LLM URLs run on the host machine. Host `./data` and `./benchmarks` are mounted into `backend`.

Alternatively, run only the FastAPI backend and Next.js Web UI directly on the host (useful during local development):

```bash
# Terminal 1: FastAPI HTTP backend (OpenAPI docs at http://127.0.0.1:8000/docs)
.venv/bin/rag serve --db data/rag.sqlite3

# Terminal 2: Next.js Web UI (http://127.0.0.1:3000, requires Node 22+)
cd frontend
npm install
npm run dev
```

Available workspaces in the Web UI: `/chat` (Grounded Q&A + Citation Inspector), `/knowledge` (upload, directory ingest, Google Drive folder ingest, document inventory), `/chunks` (dedicated Chunks Explorer), `/search` (Semantic Search), and `/eval` (Benchmark Evaluation).

#### Google Drive Folder Ingestion (OAuth 2.0)

1. In Google Cloud Console, enable the **Google Drive API** and create an **OAuth 2.0 Client ID** (Web application) with authorized redirect URI `http://localhost:3000/api/v1/connectors/gdrive/auth/callback` (and `http://127.0.0.1:8765/callback` if using CLI browser auth).
2. Set `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` in `.env` (token state is stored locally in `data/gdrive_oauth_token.json` with `0600` permissions).
3. Connect and ingest either via the Web UI (`/knowledge` -> **Ingest Google Drive Folder**) or via CLI:

```bash
# Authorize Google Drive (or pass --no-browser for headless copy/paste)
.venv/bin/rag gdrive auth
.venv/bin/rag gdrive status

# Recursively ingest a Drive folder (ID or URL) including subfolders & Google Docs/Sheets/Slides exports
.venv/bin/rag gdrive ingest "https://drive.google.com/drive/folders/<FOLDER_ID>" --db data/rag.sqlite3

# Search or ask against the Drive corpus
.venv/bin/rag search "design spec" --db data/rag.sqlite3 --root "gdrive://<FOLDER_ID>"

# Revoke and delete local OAuth token
.venv/bin/rag gdrive disconnect
```

### Tests

Run the frontend ESLint check, TypeScript check, Vitest + MSW test suite, and production Next.js build:

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Run Python linting and the unit test suite (uses in-memory fakes for OpenSearch and mocked HTTP transports for embedding/LLM calls):

```bash
.venv/bin/ruff check src tests
.venv/bin/pytest -v
```

Run the full suite including live Docker OpenSearch integration tests (requires `docker compose up -d opensearch` and `.env`):

```bash
RAG_RUN_OPENSEARCH_IT=1 .venv/bin/pytest -v
```

## Architecture & Specs

- [Published capability specs](openspec/specs/)
- [Engineering overview & decisions](docs/engineering/overview.md)
- [Security threat model](docs/security/threat-model.md)
- [OpenSpec workflow](docs/engineering/openspec-workflow.md)

## Reusable prompts

- [Check the foundation](prompts/check-bootstrap.md)
- [Discover the product](prompts/discover-product.md)
- [Implement an approved change](prompts/implement-approved-change.md)
- [Review a change independently](prompts/independent-review.md)
- [Resume a session](prompts/resume-session.md)
