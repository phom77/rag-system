from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from rag.config import DoclingConfig, JudgeConfig
from rag.docling_client import DoclingConversionResult, ExtractedPage
from rag.evaluation import (
    BenchmarkError,
    EvalQuery,
    RelevanceLabel,
    compute_ndcg_at_k,
    compute_recall_at_k,
    evaluate_qa,
    evaluate_retrieval,
    format_report_json,
    format_report_markdown,
    judge_answer,
    load_dataset,
    load_manifest,
    verify_manifest,
    write_reports,
)
from rag.ingest import ingest_directory
from rag.llm import LLMError, OpenAICompatibleLLM
from rag.retrieval import RetrievalHit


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


def _hit(source_path: str, page: int | None, ordinal: int = 0) -> RetrievalHit:
    return RetrievalHit(
        chunk_id=f"c-{source_path}-{page}-{ordinal}",
        corpus_id="corp1",
        doc_id=f"d-{source_path}",
        source_path=source_path,
        revision_id="rev1",
        config_id="cfg1",
        ordinal=ordinal,
        text=f"Text from {source_path} page {page}",
        start_char=0,
        end_char=10,
        start_line=1,
        end_line=1,
        heading_path=(),
        score=0.9,
        start_page=page,
        end_page=page,
        parser="docling:ocr=0,lang=-,table=1",
    )


def test_recall_and_ndcg_deduplicate_same_page_and_handle_empty_labels():
    labels = (
        RelevanceLabel(source_path="paper.pdf", pages=(2,), grade=2),
        RelevanceLabel(source_path="paper.pdf", pages=(5,), grade=1),
    )
    # Three chunks from page 2 + distractor; page 5 is missed.
    hits = [
        _hit("paper.pdf", 2, ordinal=0),
        _hit("paper.pdf", 2, ordinal=1),
        _hit("paper.pdf", 2, ordinal=2),
        _hit("other.pdf", 1, ordinal=0),
    ]
    recall = compute_recall_at_k(hits, labels, k=4)
    ndcg = compute_ndcg_at_k(hits, labels, k=4)
    assert recall == pytest.approx(0.5)
    # Only rank 1 gains (2^2 - 1 = 3) / log2(2) = 3.0; ideal is 3.0/1 + 1.0/log2(3).
    assert ndcg is not None
    assert 0.0 < ndcg < 1.0

    # Unanswerable query with empty labels yields None.
    assert compute_recall_at_k(hits, (), k=4) is None
    assert compute_ndcg_at_k(hits, (), k=4) is None


class _EvalKeywordEmbedder:
    model = "eval-embed:v1"
    dimension = 3

    def embed_texts(self, texts):
        vecs = []
        for t in texts:
            low = t.lower()
            if "bleu" in low or "wmt" in low:
                vecs.append([1.0, 0.05, 0.05])
            elif "attention" in low or "transformer" in low:
                vecs.append([0.05, 1.0, 0.05])
            else:
                vecs.append([0.05, 0.05, 1.0])
        return vecs


class _ScriptedLLM:
    def __init__(self, responses, model: str = "eval-llm:7b") -> None:
        self.model = model
        self._responses = list(responses)
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _setup_pdf_corpus(write, db_path, fake_store, embedder):
    write("paper-a.pdf", b"%PDF-1.4\na")

    class _DoclingStub:
        parser_key = "docling:ocr=0,lang=-,table=1"

        def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
            return DoclingConversionResult(
                pages=(
                    ExtractedPage(page_no=1, text="# Transformer\n\nAttention architecture overview."),
                    ExtractedPage(page_no=8, text="## Results\n\nWMT 2014 EN-DE achieved 28.4 BLEU."),
                ),
                full_text="# Transformer\n\nAttention architecture overview.\n\n## Results\n\nWMT 2014 EN-DE achieved 28.4 BLEU.",
                parser_key=self.parser_key,
            )

    ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=embedder,
        docling_client=_DoclingStub(),
        docling_config=DoclingConfig(),
    )


def test_evaluate_retrieval_and_qa_with_optional_judge_and_reports(
    tmp_path, write, db_path, fake_store, monkeypatch
):
    embedder = _EvalKeywordEmbedder()
    _setup_pdf_corpus(write, db_path, fake_store, embedder)

    queries = (
        EvalQuery(
            query_id="q1",
            query="What BLEU score did WMT 2014 achieve?",
            slice_name="table",
            answerability="answerable",
            relevant=(RelevanceLabel(source_path="paper-a.pdf", pages=(8,), grade=2),),
            reference_answer="28.4 BLEU.",
        ),
        EvalQuery(
            query_id="q2",
            query="What is the Transformer architecture?",
            slice_name="answerable",
            answerability="answerable",
            relevant=(RelevanceLabel(source_path="paper-a.pdf", pages=(1,), grade=1),),
        ),
        EvalQuery(
            query_id="q3",
            query="What is the company salary policy?",
            slice_name="unanswerable",
            answerability="unanswerable",
            relevant=(),
        ),
    )

    # 1. Retrieval-only skips LLM and marks Q&A/judge unmeasured.
    ret_report = evaluate_retrieval(queries, db_path, chunk_store=fake_store, embedder=embedder, k=1)
    assert ret_report.retrieval_only is True
    assert ret_report.overall.retrieval_denominator == 2
    assert ret_report.overall.mean_recall_at_k == pytest.approx(1.0)
    assert ret_report.overall.answerable_coverage is None
    assert "NOT MEASURED" in format_report_markdown(ret_report)

    # 2. Full Q&A without judge + simulated LLM error on q2.
    qa_llm = _ScriptedLLM(
        [
            json.dumps({"status": "answered", "answer": "28.4 BLEU.", "citations": ["C1"]}),
            LLMError("temporary timeout"),
            json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []}),
        ]
    )
    qa_report = evaluate_qa(queries, db_path, chunk_store=fake_store, embedder=embedder, llm=qa_llm, k=1)
    assert qa_report.overall.answerable_denominator == 2
    assert qa_report.overall.answerable_coverage == pytest.approx(0.5)
    assert qa_report.overall.unanswerable_denominator == 1
    assert qa_report.overall.unanswerable_abstention_rate == pytest.approx(1.0)
    assert qa_report.overall.verified_citation_rate == pytest.approx(1.0)
    assert qa_report.overall.expected_evidence_hit_rate == pytest.approx(1.0)
    assert qa_report.overall.dependency_error_count == 1
    assert qa_report.judge_model is None

    # 3. Full Q&A with JudgeConfig via MockTransport + report serialization.
    monkeypatch.setenv("RAG_LLM_BASE_URL", "https://judge.ngrok.app/v1")
    monkeypatch.setenv("RAG_LLM_API_KEY", "sk-judge-secret")
    monkeypatch.setenv("RAG_JUDGE_MODEL", "judge-model:14b")
    j_cfg = JudgeConfig.from_env()
    assert j_cfg.model == "judge-model:14b"
    assert "sk-judge-secret" not in repr(j_cfg)

    def judge_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"groundedness": "supported", "useful": True, "rationale": "Exact match."}
                            )
                        }
                    }
                ]
            },
        )

    judge_client = OpenAICompatibleLLM(
        j_cfg.to_llm_config(),
        client=httpx.Client(transport=httpx.MockTransport(judge_handler)),
    )
    qa_llm_2 = _ScriptedLLM(
        [
            json.dumps({"status": "answered", "answer": "28.4 BLEU.", "citations": ["C1"]}),
            json.dumps({"status": "answered", "answer": "Attention architecture.", "citations": ["C1"]}),
            json.dumps({"status": "insufficient_evidence", "answer": "", "citations": []}),
        ]
    )
    judged_report = evaluate_qa(
        queries,
        db_path,
        chunk_store=fake_store,
        embedder=embedder,
        llm=qa_llm_2,
        judge_llm=judge_client,
        k=1,
    )
    assert judged_report.judge_model == "judge-model:14b"
    assert judged_report.overall.judge_denominator == 2
    assert judged_report.overall.judge_supported_rate == pytest.approx(1.0)
    assert judged_report.overall.judge_useful_rate == pytest.approx(1.0)

    out_json = tmp_path / "reports" / "eval.json"
    out_md = tmp_path / "reports" / "eval.md"
    write_reports(judged_report, out_json=out_json, out_md=out_md)
    parsed_json = json.loads(out_json.read_text(encoding="utf-8"))
    assert parsed_json["overall"]["judge_supported_rate"] == pytest.approx(1.0)
    assert parsed_json["unmeasured_metrics"] == []
    md_text = out_md.read_text(encoding="utf-8")
    assert "# RAG Evaluation Report" in md_text
    assert "`q1`" in md_text
    assert "judge-model:14b" in md_text


def test_judge_answer_rejects_invalid_rubric_label():
    bad_judge = _ScriptedLLM([json.dumps({"groundedness": "maybe", "useful": True, "rationale": "?"})])
    with pytest.raises(LLMError, match="groundedness"):
        judge_answer("Q?", "A", [_hit("a.pdf", 1)], bad_judge)

