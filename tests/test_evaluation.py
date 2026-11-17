from __future__ import annotations

import hashlib
import json

import pytest

from rag.evaluation import BenchmarkError, load_dataset, load_manifest, verify_manifest


def test_load_and_verify_manifest_success_and_sha256_mismatch(tmp_path):
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_bytes = b"%PDF-1.4\nSynthetic paper content\n"
    (papers_dir / "paper-a.pdf").write_bytes(pdf_bytes)
    sha = hashlib.sha256(pdf_bytes).hexdigest()

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_id": "papers-v1",
                "description": "Test snapshot",
                "usage_rights": "CC-BY-4.0",
                "papers": [
                    {
                        "source_path": "paper-a.pdf",
                        "title": "Paper A",
                        "sha256": sha,
                        "license": "CC-BY-4.0",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    manifest = load_manifest(manifest_path)
    assert manifest.snapshot_id == "papers-v1"
    assert len(manifest.papers) == 1
    verify_manifest(manifest, papers_dir)

    # Corrupt file triggers explicit SHA-256 mismatch.
    (papers_dir / "paper-a.pdf").write_bytes(b"%PDF-1.4\nTampered\n")
    with pytest.raises(BenchmarkError, match="SHA-256 mismatch"):
        verify_manifest(manifest, papers_dir)

    # Missing file fails cleanly.
    (papers_dir / "paper-a.pdf").unlink()
    with pytest.raises(BenchmarkError, match="missing"):
        verify_manifest(manifest, papers_dir)


def test_load_dataset_validates_schema_duplicates_and_answerability(tmp_path):
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "query_id": "q1",
                        "query": "What is the F1 score?",
                        "slice": "table",
                        "answerability": "answerable",
                        "relevant": [{"source_path": "paper-a.pdf", "pages": [3, 4], "grade": 2}],
                    }
                ),
                json.dumps(
                    {
                        "query_id": "q2",
                        "query": "What is the salary?",
                        "slice": "unanswerable",
                        "answerability": "unanswerable",
                        "relevant": [],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    queries = load_dataset(dataset_path)
    assert len(queries) == 2
    assert queries[0].relevant[0].pages == (3, 4)
    assert queries[0].relevant[0].grade == 2
    assert queries[1].answerability == "unanswerable"

    # Duplicate query_id
    dup_path = tmp_path / "dup.jsonl"
    dup_path.write_text(
        json.dumps({"query_id": "q1", "query": "A", "answerability": "unanswerable", "relevant": []})
        + "\n"
        + json.dumps({"query_id": "q1", "query": "B", "answerability": "unanswerable", "relevant": []}),
        encoding="utf-8",
    )
    with pytest.raises(BenchmarkError, match="duplicate query_id"):
        load_dataset(dup_path)

    # Invalid answerability
    bad_ans = tmp_path / "bad_ans.jsonl"
    bad_ans.write_text(
        json.dumps({"query_id": "q1", "query": "A", "answerability": "maybe", "relevant": []}),
        encoding="utf-8",
    )
    with pytest.raises(BenchmarkError, match="invalid answerability"):
        load_dataset(bad_ans)
