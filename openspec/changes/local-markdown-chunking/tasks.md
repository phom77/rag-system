# Tasks

Implement against the [document-chunking spec](specs/document-chunking/spec.md) and the [design](design.md). Use only synthetic fixtures under `tests/fixtures/`. For each check, record the command and the observed result. Pause and return to the user if a task needs a new dependency, a change to the storage location, or behavior outside the spec.

## Checkpoint 0 — Approve the plan

Record the user's approval of the proposed runtime (Python + venv + argparse), the character-based sizing defaults, and the 10 MiB file limit in the [proposal](proposal.md) before starting group 1. **Approved on 2026-11-12. See the proposal.**

## 1. Project scaffold

- [x] 1.1 Add `pyproject.toml` (package `rag`, `src/` layout, `langchain-text-splitters>=1.1,<2`, dev extra `pytest`), the `rag` console script, and `data/` and `.venv/` entries in `.gitignore`. Verify that `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'` succeeds and that `.venv/bin/rag --help` prints usage.

## 2. Discovery, validation, and normalization

- [x] 2.1 Implement directory discovery (recursive, `.md`/`.markdown`, skip hidden entries and symbolic links, sorted order). Verify with pytest using a temporary tree that contains nested, hidden, symbolic-link, and non-Markdown files.
- [x] 2.2 Implement validation and normalization (size limit, strict UTF-8, BOM, NFC, LF, control characters, empty text). Verify with pytest: NFD and NFC Vietnamese produce the same revision ID, CRLF produces the same revision ID, and invalid, oversized, and empty inputs are rejected with distinct reasons.

## 3. Splitting and lineage

- [x] 3.1 Implement passage splitting with the LangChain Markdown splitter and `add_start_index`, plus line ranges and heading paths. Verify with pytest on a mixed English/Vietnamese fixture: every passage is within `chunk_size`, `content[start:end] == text`, the order is preserved, a short document yields one passage, and a `#` inside a code fence is not treated as a heading.
- [x] 3.2 Implement stable IDs and the configuration hash. Verify with pytest that IDs are deterministic across runs and that changing `chunk_size` changes `config_id`.

## 4. SQLite storage and ingestion run

- [x] 4.1 Implement the schema with `user_version` and the per-file transactional writes. Verify with pytest: a re-run adds no rows, a changed file switches the current revision, a fault injected during chunk insert leaves the previous state intact, and an unknown `user_version` is refused.
- [x] 4.2 Implement the run orchestration, removal marking, run records, and exit codes. Verify with pytest: a deleted file is marked removed with no current passages, a mixed valid/invalid folder exits `1` and stores the valid files, and a missing directory exits `2` without creating rows.

## 5. CLI and documentation

- [x] 5.1 Wire `rag ingest <dir> [--db] [--chunk-size] [--chunk-overlap] [--max-bytes]` and `rag show <source-path> [--db]`, with a summary that contains no document text. Verify with a CLI-level pytest using `subprocess` and by running both commands on `tests/fixtures/sample_corpus`.
- [x] 5.2 Document setup and usage in `README.md`. Verify that the documented commands run as written in a clean venv.

## 6. End-to-end check

- [x] 6.1 Run the full pytest suite and `openspec validate local-markdown-chunking --strict`. Then ingest the sample corpus twice, edit one file, delete another, and ingest again. Verify the reported outcomes against the spec scenarios and record the results in this file.

### Verification results (2026-11-12)

- Environment: Python 3.13.18 (`python3.13 -m venv`), `langchain-text-splitters==1.1.3`, `langchain-core==1.8.0`, `pytest==9.2.0` (note: default system Python 3.15 lacked a prebuilt `zstandard` wheel and `python3-devel`, so Python 3.13 is used and documented in `README.md`).
- `.venv/bin/pytest -v`: `31 passed in 1.14s` (`PASS`).
- Clean venv check (`/tmp/rag-clean-venv` with `python3.13 -m venv` + `pip install -e '.[dev]'` + `pytest -q`): `31 passed in 1.26s` (`PASS`).
- `openspec validate local-markdown-chunking --strict`: `Change 'local-markdown-chunking' is valid` (`PASS`).
- E2E CLI check on copied `tests/fixtures/sample_corpus` (`--chunk-size 500 --chunk-overlap 60`):
  - Initial `rag ingest`: `new: 2`, `current passages: 6` (`PASS`).
  - Idempotent rerun `rag ingest`: `unchanged: 2`, `current passages: 6` (`PASS`).
  - `rag show huong-dan-van-hanh.md`: printed 5 passages with character offsets, line ranges, and heading paths (`PASS`).
  - Edit `huong-dan-van-hanh.md`, delete `guides/release-notes.markdown`, rerun `rag ingest`: `updated: 1`, `removed: 1`, `current passages: 5`, listed `Removed: guides/release-notes.markdown` (`PASS`).

## Workflow follow-up

- Reconcile `core-rag-baseline` (first format, ingestion tasks, capability boundary) with this change.
- After review and authorization, sync the spec and archive the change.
