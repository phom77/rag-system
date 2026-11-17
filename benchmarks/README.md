# Scientific Paper Benchmark (`benchmarks/`)

This directory holds the versioned benchmark configuration and query ground truth for evaluating the RAG pipeline on scientific research papers (PDFs).

- `papers/` — Place your local `.pdf` papers here (PDF files are git-ignored so large or license-restricted papers are never committed).
- `manifest.json` — Records the corpus snapshot ID, paper provenance/licenses, and expected SHA-256 checksums.
- `dataset.jsonl` — Ground-truth queries and page-level relevance labels (`(source_path, pages, grade)`). See `dataset.example.jsonl` for the JSONL schema.
- `reports/` — Generated JSON and Markdown evaluation reports (git-ignored).

## Quick workflow

1. Copy your PDF papers into `benchmarks/papers/`.
2. Compute each file's SHA-256 (`sha256sum benchmarks/papers/*.pdf`) and register them in `benchmarks/manifest.json`.
3. Add labeled evaluation queries to `benchmarks/dataset.jsonl` (`answerable`, `partial`, `unanswerable`, `table`, `prompt_injection`).
4. Start Docker OpenSearch and Docling Serve, then ingest the benchmark corpus:

```bash
docker compose up -d opensearch docling-serve
.venv/bin/rag ingest benchmarks/papers --db data/rag.sqlite3
```

5. Run retrieval-only or full Q&A evaluation:

```bash
.venv/bin/rag eval \
  --dataset benchmarks/dataset.jsonl \
  --manifest benchmarks/manifest.json \
  --papers-dir benchmarks/papers \
  --verify-manifest \
  --db data/rag.sqlite3 \
  --root benchmarks/papers \
  --k 5 \
  --out-json benchmarks/reports/baseline.json \
  --out-md benchmarks/reports/baseline.md
```
