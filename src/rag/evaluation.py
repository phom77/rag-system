"""Benchmark loading, retrieval/Q&A scoring, optional judge, and reporting."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

VALID_ANSWERABILITY = frozenset({"answerable", "partial", "unanswerable"})


class BenchmarkError(Exception):
    """Raised when a benchmark manifest, dataset, or snapshot check is invalid."""


@dataclass(frozen=True)
class PaperEntry:
    """Single paper entry in ``manifest.json``."""

    source_path: str
    title: str
    sha256: str
    source_url: str | None = None
    license: str | None = None


@dataclass(frozen=True)
class BenchmarkManifest:
    """Versioned corpus snapshot manifest."""

    schema_version: int
    snapshot_id: str
    description: str
    usage_rights: str
    papers: tuple[PaperEntry, ...]


@dataclass(frozen=True)
class RelevanceLabel:
    """Ground-truth relevance label scoped to a source file and optional pages."""

    source_path: str
    pages: tuple[int, ...] | None = None
    grade: int = 1


@dataclass(frozen=True)
class EvalQuery:
    """Single labeled query from ``dataset.jsonl``."""

    query_id: str
    query: str
    slice_name: str
    answerability: str
    relevant: tuple[RelevanceLabel, ...]
    reference_answer: str | None = None


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path: Path) -> BenchmarkManifest:
    """Load and validate ``manifest.json``."""
    if not path.is_file():
        raise BenchmarkError(f"manifest not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BenchmarkError(f"failed to parse manifest {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise BenchmarkError("manifest must be a JSON object")

    schema_version = raw.get("schema_version")
    if schema_version != 1:
        raise BenchmarkError(f"unsupported manifest schema_version: {schema_version!r} (expected 1)")

    snapshot_id = str(raw.get("snapshot_id") or "").strip()
    if not snapshot_id:
        raise BenchmarkError("manifest must define a non-empty 'snapshot_id'")

    papers_raw = raw.get("papers")
    if not isinstance(papers_raw, list):
        raise BenchmarkError("manifest 'papers' must be a list")

    papers: list[PaperEntry] = []
    seen_paths: set[str] = set()
    for idx, item in enumerate(papers_raw):
        if not isinstance(item, dict):
            raise BenchmarkError(f"manifest papers[{idx}] must be an object")
        source_path = str(item.get("source_path") or "").strip()
        title = str(item.get("title") or "").strip()
        sha256 = str(item.get("sha256") or "").strip().lower()
        if not source_path or source_path in seen_paths:
            raise BenchmarkError(f"manifest papers[{idx}] has invalid or duplicate source_path: {source_path!r}")
        if not title:
            raise BenchmarkError(f"manifest papers[{idx}] must define a non-empty title")
        if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            raise BenchmarkError(f"manifest papers[{idx}] sha256 must be 64 hex chars, got {sha256!r}")
        seen_paths.add(source_path)
        papers.append(
            PaperEntry(
                source_path=source_path,
                title=title,
                sha256=sha256,
                source_url=str(item["source_url"]).strip() if item.get("source_url") else None,
                license=str(item["license"]).strip() if item.get("license") else None,
            )
        )

    return BenchmarkManifest(
        schema_version=schema_version,
        snapshot_id=snapshot_id,
        description=str(raw.get("description") or "").strip(),
        usage_rights=str(raw.get("usage_rights") or "").strip(),
        papers=tuple(papers),
    )


def verify_manifest(manifest: BenchmarkManifest, papers_dir: Path) -> None:
    """Verify every paper listed in ``manifest`` exists in ``papers_dir`` with matching SHA-256."""
    if not papers_dir.is_dir():
        raise BenchmarkError(f"papers directory not found: {papers_dir}")
    if not manifest.papers:
        raise BenchmarkError("manifest contains no papers to verify")

    for paper in manifest.papers:
        candidate = (papers_dir / paper.source_path).resolve()
        try:
            candidate.relative_to(papers_dir.resolve())
        except ValueError as exc:
            raise BenchmarkError(f"manifest source_path escapes papers_dir: {paper.source_path!r}") from exc
        if not candidate.is_file():
            raise BenchmarkError(f"manifest paper missing: {paper.source_path}")
        actual = _file_sha256(candidate)
        if actual != paper.sha256:
            raise BenchmarkError(
                f"SHA-256 mismatch for {paper.source_path}: expected {paper.sha256}, got {actual}"
            )


def load_dataset(path: Path) -> tuple[EvalQuery, ...]:
    """Load and validate labeled queries from a JSONL dataset file."""
    if not path.is_file():
        raise BenchmarkError(f"dataset not found: {path}")

    queries: list[EvalQuery] = []
    seen_ids: set[str] = set()
    lines = path.read_text(encoding="utf-8").splitlines()
    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except ValueError as exc:
            raise BenchmarkError(f"invalid JSON at {path}:{line_no}: {exc}") from exc
        if not isinstance(obj, dict):
            raise BenchmarkError(f"dataset line {line_no} must be a JSON object")

        qid = str(obj.get("query_id") or "").strip()
        if not qid:
            raise BenchmarkError(f"dataset line {line_no} missing non-empty 'query_id'")
        if qid in seen_ids:
            raise BenchmarkError(f"duplicate query_id {qid!r} at line {line_no}")
        seen_ids.add(qid)

        query_text = str(obj.get("query") or "").strip()
        if not query_text:
            raise BenchmarkError(f"query {qid!r} must have non-empty 'query'")

        slice_name = str(obj.get("slice") or "default").strip() or "default"
        answerability = str(obj.get("answerability") or "").strip()
        if answerability not in VALID_ANSWERABILITY:
            raise BenchmarkError(
                f"query {qid!r} has invalid answerability {answerability!r} "
                f"(expected one of {sorted(VALID_ANSWERABILITY)})"
            )

        rel_raw = obj.get("relevant")
        if not isinstance(rel_raw, list):
            raise BenchmarkError(f"query {qid!r} field 'relevant' must be a list")

        labels: list[RelevanceLabel] = []
        for idx, item in enumerate(rel_raw):
            if not isinstance(item, dict):
                raise BenchmarkError(f"query {qid!r} relevant[{idx}] must be an object")
            src = str(item.get("source_path") or "").strip()
            if not src:
                raise BenchmarkError(f"query {qid!r} relevant[{idx}] missing source_path")
            pages_raw = item.get("pages")
            pages: tuple[int, ...] | None
            if pages_raw is None:
                pages = None
            else:
                if not isinstance(pages_raw, list) or not pages_raw:
                    raise BenchmarkError(f"query {qid!r} relevant[{idx}].pages must be null or a non-empty list")
                parsed_pages: list[int] = []
                for p in pages_raw:
                    if not isinstance(p, int) or isinstance(p, bool) or p < 1:
                        raise BenchmarkError(f"query {qid!r} relevant[{idx}] has invalid page number {p!r}")
                    parsed_pages.append(p)
                pages = tuple(dict.fromkeys(parsed_pages))
            grade = item.get("grade", 1)
            if not isinstance(grade, int) or isinstance(grade, bool) or grade < 1:
                raise BenchmarkError(f"query {qid!r} relevant[{idx}] grade must be integer >= 1, got {grade!r}")
            labels.append(RelevanceLabel(source_path=src, pages=pages, grade=grade))

        if answerability == "unanswerable" and labels:
            raise BenchmarkError(f"unanswerable query {qid!r} must have empty 'relevant' labels")

        ref_answer = obj.get("reference_answer")
        if ref_answer is not None and not isinstance(ref_answer, str):
            raise BenchmarkError(f"query {qid!r} reference_answer must be a string")

        queries.append(
            EvalQuery(
                query_id=qid,
                query=query_text,
                slice_name=slice_name,
                answerability=answerability,
                relevant=tuple(labels),
                reference_answer=ref_answer.strip() if isinstance(ref_answer, str) and ref_answer.strip() else None,
            )
        )

    if not queries:
        raise BenchmarkError(f"dataset {path} contains no queries; populate it before running evaluation")
    return tuple(queries)
