from __future__ import annotations

import os
import sqlite3

from rag import storage
from rag.config import DoclingConfig
from rag.docling_client import DoclingConversionResult, DoclingServiceUnavailableError, ExtractedPage
from rag.ingest import ingest_directory
from rag.normalize import RejectedInput


def test_deleted_file_is_marked_removed_with_no_current_passages(write, db_path, fake_store, fake_embedder):
    write("keep.md", "# Keep\n\nStay here.\n")
    p2 = write("drop.md", "# Drop\n\nWill be deleted.\n")

    first = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)
    assert first.counts["new"] == 2
    assert first.total_passages == 2

    p2.unlink()
    second = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert second.counts["unchanged"] == 1
    assert second.counts["removed"] == 1
    assert second.total_passages == 1
    assert second.exit_code == 0

    conn = storage.connect(db_path)
    try:
        assert len(storage.find_documents(conn, "keep.md")) == 1
        assert storage.find_documents(conn, "drop.md") == []
    finally:
        conn.close()


def test_mixed_valid_and_invalid_folder_exits_1_and_stores_valid_files(write, db_path, fake_store, fake_embedder):
    write("good.md", "# Good\n\nValid Vietnamese: xin chào thế giới.\n")
    write("bad-utf8.md", b"\xff\xfe invalid utf8")
    write("empty.md", "   \n\t  ")
    os.symlink(write.root / "good.md", write.root / "link.md")

    report = ingest_directory(write.root, db_path, chunk_store=fake_store, embedder=fake_embedder)

    assert report.counts["new"] == 1
    assert report.counts["rejected"] == 2
    assert report.counts["skipped"] == 1
    assert report.total_passages == 1
    assert report.exit_code == 1

    with sqlite3.connect(db_path) as conn:
        run_files = conn.execute(
            "SELECT source_path, outcome, reason FROM run_files ORDER BY source_path"
        ).fetchall()
    outcomes = {path: (outcome, reason) for path, outcome, reason in run_files}
    assert outcomes["good.md"][0] == "new"
    assert outcomes["bad-utf8.md"][0] == "rejected"
    assert "UTF-8" in outcomes["bad-utf8.md"][1]
    assert outcomes["empty.md"][0] == "rejected"
    assert "no readable text" in outcomes["empty.md"][1]
    assert outcomes["link.md"][0] == "skipped"


class _FakeDoclingConverter:
    def __init__(self, responses: dict[str, DoclingConversionResult | Exception], parser_key: str = "docling:ocr=0,lang=-,table=1") -> None:
        self._responses = responses
        self.parser_key = parser_key
        self.calls: list[str] = []

    def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
        self.calls.append(filename)
        item = self._responses[filename]
        if isinstance(item, Exception):
            raise item
        return item


def test_multi_format_ingest_skips_unchanged_pdf_and_reextracts_on_change(
    write, db_path, fake_store, fake_embedder
):
    write("notes.txt", "Plain text note.\n")
    pdf_path = write("manual.pdf", b"%PDF-1.4\nv1")

    docling = _FakeDoclingConverter(
        {
            "manual.pdf": DoclingConversionResult(
                pages=(
                    ExtractedPage(page_no=1, text="# Manual\n\nPage 1 body."),
                    ExtractedPage(page_no=2, text="## Rules\n\nPage 2 body."),
                ),
                full_text="# Manual\n\nPage 1 body.\n\n## Rules\n\nPage 2 body.",
                parser_key="docling:ocr=0,lang=-,table=1",
            )
        }
    )

    first = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        docling_client=docling,
    )
    assert first.counts["new"] == 2
    assert docling.calls == ["manual.pdf"]
    embed_calls_after_first = len(fake_embedder.calls)

    # Second run with identical PDF bytes and settings skips Docling and embedding.
    second = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        docling_client=docling,
    )
    assert second.counts["unchanged"] == 2
    assert docling.calls == ["manual.pdf"]
    assert len(fake_embedder.calls) == embed_calls_after_first

    # Changing OCR config triggers re-extraction even when PDF bytes are unchanged.
    docling_ocr = _FakeDoclingConverter(
        {
            "manual.pdf": DoclingConversionResult(
                pages=(ExtractedPage(page_no=1, text="# Manual OCR\n\nUpdated."),),
                full_text="# Manual OCR\n\nUpdated.",
                parser_key="docling:ocr=1,lang=vi+en,table=1",
            )
        },
        parser_key="docling:ocr=1,lang=vi+en,table=1",
    )
    third = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        docling_client=docling_ocr,
        docling_config=DoclingConfig(ocr=True),
    )
    assert third.counts["updated"] == 1
    assert third.counts["unchanged"] == 1
    assert docling_ocr.calls == ["manual.pdf"]

    # Changing PDF bytes also triggers re-extraction.
    pdf_path.write_bytes(b"%PDF-1.4\nv2")
    fourth = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        docling_client=docling_ocr,
        docling_config=DoclingConfig(ocr=True),
    )
    assert fourth.counts["updated"] == 1
    assert docling_ocr.calls == ["manual.pdf", "manual.pdf"]


def test_docling_failure_and_encrypted_pdf_are_isolated_per_file(
    write, db_path, fake_store, fake_embedder
):
    write("ok.md", "# OK\n\nStill works.\n")
    write("locked.pdf", b"%PDF-1.4\nlocked")
    write("broken.docx", b"PK\x03\x04")

    docling = _FakeDoclingConverter(
        {
            "locked.pdf": RejectedInput("PDF is password-protected (Incorrect password)"),
            "broken.docx": DoclingServiceUnavailableError("docling-serve unreachable"),
        }
    )

    report = ingest_directory(
        write.root,
        db_path,
        chunk_store=fake_store,
        embedder=fake_embedder,
        docling_client=docling,
    )
    assert report.exit_code == 1
    assert report.counts["new"] == 1
    assert report.counts["rejected"] == 1
    assert report.counts["failed"] == 1
    assert report.by_outcome("rejected")[0].source_path == "locked.pdf"
    assert report.by_outcome("failed")[0].source_path == "broken.docx"
