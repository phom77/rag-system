from __future__ import annotations

import httpx
import pytest

from rag.config import DoclingConfig
from rag.docling_client import DoclingServeClient
from rag.extractors import PLAIN_TEXT_PARSER_KEY, extract_file


def test_plain_text_and_markdown_bypass_docling(write):
    md_path = write("guide.md", "# Title\n\nNội dung tiếng Việt.\n")
    txt_path = write("notes.txt", "Line 1\r\nLine 2\r\n")

    md_doc = extract_file(md_path, docling_client=None)
    txt_doc = extract_file(txt_path, docling_client=None)

    assert md_doc.parser_key == PLAIN_TEXT_PARSER_KEY
    assert md_doc.pages[0].page_no is None
    assert txt_doc.parser_key == PLAIN_TEXT_PARSER_KEY
    assert txt_doc.full_text == "Line 1\nLine 2\n"


def test_pdf_routes_through_docling_client(write):
    pdf_path = write("handbook.pdf", b"%PDF-1.4\n...")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "success",
                "document": {
                    "json_content": {
                        "texts": [
                            {"label": "section_header", "level": 1, "text": "Intro", "prov": [{"page_no": 1}]},
                            {"label": "text", "text": "Hello from PDF.", "prov": [{"page_no": 1}]},
                        ]
                    }
                },
            },
        )

    client = DoclingServeClient(
        DoclingConfig(),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    doc = extract_file(pdf_path, docling_client=client)

    assert doc.parser_key == client.parser_key
    assert len(doc.pages) == 1
    assert doc.pages[0].page_no == 1
    assert "# Intro" in doc.full_text
    assert "Hello from PDF." in doc.full_text
