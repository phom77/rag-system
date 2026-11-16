from __future__ import annotations

import pytest

from rag import ids
from rag.chunking import ChunkConfig, split_extracted_document, split_markdown
from rag.normalize import normalize_bytes

from conftest import SAMPLE_CORPUS

SAMPLE = SAMPLE_CORPUS / "huong-dan-van-hanh.md"


@pytest.fixture
def sample_text() -> str:
    return normalize_bytes(SAMPLE.read_bytes())


def test_long_document_is_split_within_size_and_in_order(sample_text):
    config = ChunkConfig(chunk_size=400, chunk_overlap=60)
    passages = split_markdown(sample_text, config)

    assert len(passages) > 3
    assert [p.ordinal for p in passages] == list(range(len(passages)))
    assert all(len(p.text) <= config.chunk_size for p in passages)
    assert [p.start_char for p in passages] == sorted(p.start_char for p in passages)


def test_offsets_and_lines_resolve_to_the_source(sample_text):
    passages = split_markdown(sample_text, ChunkConfig(chunk_size=300, chunk_overlap=50))
    lines = sample_text.split("\n")

    for p in passages:
        assert sample_text[p.start_char : p.end_char] == p.text
        first_line = p.text.split("\n")[0]
        assert first_line in lines[p.start_line - 1]
        last_line = p.text.split("\n")[-1]
        assert last_line in lines[p.end_line - 1]


def test_heading_path_follows_markdown_structure(sample_text):
    passages = split_markdown(sample_text, ChunkConfig(chunk_size=300, chunk_overlap=0))
    by_start = {p.text.split("\n")[0]: p.heading_path for p in passages}

    assert by_start["### Bước 2: Kiểm tra và chuẩn hóa"] == (
        "Hướng dẫn vận hành kho tài liệu",
        "Quy trình nạp tài liệu",
        "Bước 2: Kiểm tra và chuẩn hóa",
    )
    assert by_start["## Câu hỏi thường gặp"] == ("Hướng dẫn vận hành kho tài liệu", "Câu hỏi thường gặp")


def test_hash_inside_code_fence_is_not_a_heading():
    text = "# Top\n\n```bash\n# not a heading\necho hi\n```\n\nAfter the fence.\n"
    passages = split_markdown(text, ChunkConfig(chunk_size=20, chunk_overlap=0))
    after = next(p for p in passages if "After the fence." in p.text)
    assert after.heading_path == ("Top",)


def test_short_document_yields_one_full_passage():
    text = "# Short\n\nMột đoạn ngắn.\n"
    passages = split_markdown(text, ChunkConfig())
    assert len(passages) == 1
    assert passages[0].text == text.strip()
    assert passages[0].heading_path == ("Short",)
    assert (passages[0].start_line, passages[0].end_line) == (1, 3)


def test_ids_are_deterministic_and_config_sensitive():
    a, b = ChunkConfig(), ChunkConfig()
    assert a.config_id == b.config_id
    assert ChunkConfig(chunk_size=500).config_id != a.config_id
    assert ChunkConfig(chunk_overlap=10).config_id != a.config_id

    doc = ids.doc_id(ids.corpus_id("/corpus"), "a.md")
    assert doc == ids.doc_id(ids.corpus_id("/corpus"), "a.md")
    assert doc != ids.doc_id(ids.corpus_id("/other"), "a.md")
    assert ids.chunk_id(doc, "r", a.config_id, 0) != ids.chunk_id(doc, "r", a.config_id, 1)


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (100, 100), (100, -1)])
def test_invalid_config_is_refused(size, overlap):
    with pytest.raises(ValueError):
        ChunkConfig(chunk_size=size, chunk_overlap=overlap)


def test_split_extracted_document_maps_page_ranges_across_passages():
    cfg = ChunkConfig(chunk_size=120, chunk_overlap=20)
    pages = [
        (1, "# Title\n\nFirst page paragraph one. First page paragraph two."),
        (2, "## Details\n\nSecond page content with more words to stay separate."),
    ]
    full_text, passages = split_extracted_document(pages, cfg, parser="docling:ocr=0,lang=-,table=1")

    assert len(passages) >= 2
    assert all(full_text[p.start_char : p.end_char] == p.text for p in passages)
    assert passages[0].start_page == 1
    assert passages[0].parser == "docling:ocr=0,lang=-,table=1"
    assert any(p.start_page == 2 for p in passages)
    assert passages[-1].end_page == 2
    assert passages[-1].heading_path == ("Title", "Details")
