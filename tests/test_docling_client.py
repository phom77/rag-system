from __future__ import annotations

import httpx
import pytest

from rag.config import DoclingConfig
from rag.docling_client import (
    PASSWORD_PROTECTED_PDF_DETAIL,
    DoclingConversionError,
    DoclingServeClient,
    DoclingServiceUnavailableError,
    extract_pages_from_docling_json,
    is_encrypted_pdf,
    resolve_easyocr_languages,
)
from rag.normalize import RejectedInput


def test_easyocr_language_resolution_keeps_english_last():
    assert resolve_easyocr_languages(["en", "vi"]) == ["vi", "en"]
    assert resolve_easyocr_languages(["zh-Hans", "en"]) == ["ch_sim", "en"]


def test_docling_client_extracts_multipage_headings_and_tables():
    captured_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(
            200,
            json={
                "status": "success",
                "document": {
                    "json_content": {
                        "origin": {"mimetype": "application/pdf"},
                        "texts": [
                            {"label": "title", "level": 1, "text": "Tài liệu nội bộ", "prov": [{"page_no": 1}]},
                            {"label": "text", "text": "Đoạn trang một.", "prov": [{"page_no": 1}]},
                            {"label": "section_header", "level": 2, "text": "Bảng biểu", "prov": [{"page_no": 2}]},
                        ],
                        "tables": [
                            {
                                "prov": [{"page_no": 2}],
                                "data": {
                                    "table_cells": [
                                        {"start_row_offset_idx": 0, "start_col_offset_idx": 0, "text": "Mục"},
                                        {"start_row_offset_idx": 0, "start_col_offset_idx": 1, "text": "Giá trị"},
                                        {"start_row_offset_idx": 1, "start_col_offset_idx": 0, "text": "Nghỉ phép"},
                                        {"start_row_offset_idx": 1, "start_col_offset_idx": 1, "text": "12 ngày"},
                                    ]
                                },
                            }
                        ],
                    }
                },
            },
        )

    cfg = DoclingConfig(url="http://docling.local:5001", ocr=True, ocr_languages=("vi", "en"))
    client = DoclingServeClient(cfg, client=httpx.Client(transport=httpx.MockTransport(handler)))

    assert client.health() is True
    res = client.convert_bytes("handbook.pdf", b"%PDF-1.4\n...")

    assert res.mimetype == "application/pdf"
    assert res.parser_key == cfg.parser_key
    assert len(res.pages) == 2
    assert res.pages[0].page_no == 1
    assert "# Tài liệu nội bộ" in res.pages[0].text
    assert "Đoạn trang một." in res.pages[0].text
    assert res.pages[1].page_no == 2
    assert "## Bảng biểu" in res.pages[1].text
    assert "| Mục | Giá trị |" in res.pages[1].text
    assert "| Nghỉ phép | 12 ngày |" in res.pages[1].text


def test_docling_client_falls_back_to_md_content_and_rejects_textless():
    def md_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "success", "document": {"json_content": {}, "md_content": "# Fallback\n\nBody.\n"}},
        )

    cfg = DoclingConfig()
    res = DoclingServeClient(
        cfg, client=httpx.Client(transport=httpx.MockTransport(md_handler))
    ).convert_bytes("file.docx", b"PK\x03\x04")
    assert len(res.pages) == 1
    assert res.pages[0].page_no is None
    assert "# Fallback" in res.full_text

    def empty_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "success", "document": {"json_content": {}, "md_content": "  "}})

    with pytest.raises(RejectedInput, match="no readable text"):
        DoclingServeClient(
            cfg, client=httpx.Client(transport=httpx.MockTransport(empty_handler))
        ).convert_bytes("empty.pdf", b"%PDF-1.4")


def test_encrypted_pdf_detection_and_service_errors():
    prefix = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    xref_offset = len(prefix)
    encrypted_pdf = (
        prefix
        + b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \n"
        + f"trailer\n<< /Size 2 /Encrypt 5 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    assert is_encrypted_pdf(encrypted_pdf) is True
    assert is_encrypted_pdf(b"%PDF-1.4\nplain text\n%%EOF\n") is False

    def load_fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "failure", "errors": [{"error_message": "Could not load document with key abc"}]},
        )

    cfg = DoclingConfig()
    with pytest.raises(RejectedInput, match="password-protected"):
        DoclingServeClient(
            cfg, client=httpx.Client(transport=httpx.MockTransport(load_fail_handler))
        ).convert_bytes("secret.pdf", encrypted_pdf)

    def http_503(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="busy")

    with pytest.raises(DoclingServiceUnavailableError, match="HTTP 503"):
        DoclingServeClient(
            cfg, client=httpx.Client(transport=httpx.MockTransport(http_503))
        ).convert_bytes("doc.pdf", b"%PDF-1.4")

    def conn_err(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(DoclingServiceUnavailableError, match="ConnectError"):
        DoclingServeClient(
            cfg, client=httpx.Client(transport=httpx.MockTransport(conn_err))
        ).convert_bytes("doc.pdf", b"%PDF-1.4")

    def bad_json(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    with pytest.raises(DoclingConversionError, match="invalid JSON"):
        DoclingServeClient(
            cfg, client=httpx.Client(transport=httpx.MockTransport(bad_json))
        ).convert_bytes("doc.pdf", b"%PDF-1.4")


def test_extract_pages_handles_uncaptioned_pictures_placeholder():
    pages = extract_pages_from_docling_json({"texts": [], "tables": [], "pictures": [{"prov": [{"page_no": 1}]}]})
    assert len(pages) == 1
    assert pages[0].text == "<!-- image -->"
    assert pages[0].page_no == 1
