# RAG repository

This repository supports product discovery and development through approved RAG changes. Read [AGENTS.md](AGENTS.md) for the shared contract and task-specific rules. See [coding agent compatibility](docs/agent-compatibility.md) to check how your client loads the instructions.

## Local Markdown chunking CLI

Requires Python 3.12 or 3.13 (some dependencies lack prebuilt wheels on Python 3.15).

### Setup

```bash
python3.13 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

### Usage

Ingest all Markdown files (`.md`, `.markdown`) recursively from a directory into SQLite (default `data/rag.sqlite3`):

```bash
.venv/bin/rag ingest tests/fixtures/sample_corpus --db data/rag.sqlite3
```

Common options:

- `--chunk-size` (default `1000`): maximum passage length in characters.
- `--chunk-overlap` (default `150`): overlap between consecutive passages in characters.
- `--max-bytes` (default `10485760`): maximum file size in bytes (10 MiB).

Inspect the current passages of an ingested file:

```bash
.venv/bin/rag show huong-dan-van-hanh.md --db data/rag.sqlite3
```

Run the test suite:

```bash
.venv/bin/pytest
```

## Start discovery

1. Use the [discovery prompt](prompts/discover-product.md) to identify use cases, corpora you have permission to use, and expected behavior when evidence is missing.
2. Record findings in the [PRD](docs/product/prd.md), [user journeys](docs/product/user-journeys.md), [acceptance criteria](docs/product/acceptance-criteria.md), and [quality attributes](docs/product/quality-attributes.md).
3. Use the [engineering overview](docs/engineering/overview.md) to present open decisions. Follow the [OpenSpec workflow](docs/engineering/openspec-workflow.md) for approved changes.

## Reusable prompts

- [Check the foundation](prompts/check-bootstrap.md)
- [Discover the product](prompts/discover-product.md)
- [Implement an approved change](prompts/implement-approved-change.md)
- [Review a change independently](prompts/independent-review.md)
- [Resume a session](prompts/resume-session.md)
