from __future__ import annotations

import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from rag import ids, storage
from rag.config import DoclingConfig, GoogleDriveConfig
from rag.docling_client import DoclingConversionResult, ExtractedPage
from rag.gdrive import FOLDER_MIME_TYPE, SHORTCUT_MIME_TYPE, GoogleDriveClient, GoogleOAuthClient, OAuthToken
from rag.ingest import ingest_gdrive_folder
from rag.retrieval import retrieve_chunks


class _FakeDoclingConverter:
    def __init__(self, responses: dict[str, DoclingConversionResult | Exception]) -> None:
        self._responses = responses
        self.parser_key = "docling:ocr=0,lang=-,table=1"
        self.calls: list[str] = []

    def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
        self.calls.append(filename)
        item = self._responses[filename]
        if isinstance(item, Exception):
            raise item
        return item


def _make_drive_client(tmp_path, state: dict[str, object]) -> tuple[GoogleOAuthClient, GoogleDriveClient]:
    cfg = GoogleDriveConfig(
        client_id="cid",
        client_secret="sec",
        token_path=tmp_path / "gdrive_token.json",
    )
    oauth = GoogleOAuthClient(cfg)
    oauth.token_store.save(
        OAuthToken(access_token="tok-1", refresh_token="ref-1", expires_at=time.time() + 3600)
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        root_id = str(state["root_id"])
        sub_id = str(state["sub_id"])
        if url.startswith(f"https://www.googleapis.com/drive/v3/files/{root_id}?"):
            return httpx.Response(
                200,
                json={"id": root_id, "name": "KnowledgeRoot", "mimeType": FOLDER_MIME_TYPE, "trashed": False},
            )
        if url.startswith("https://www.googleapis.com/drive/v3/files?"):
            q = parse_qs(urlparse(url).query).get("q", [""])[0]
            if f"'{root_id}' in parents" in q:
                return httpx.Response(200, json={"files": state["root_children"]})
            if f"'{sub_id}' in parents" in q:
                if state.get("fail_sub"):
                    return httpx.Response(500, json={"error": {"message": "Drive transient error"}})
                return httpx.Response(200, json={"files": state["sub_children"]})
        for file_id, payload in dict(state["contents"]).items():
            if f"/files/{file_id}/export" in url or f"/files/{file_id}?" in url:
                if isinstance(payload, int):
                    return httpx.Response(payload, json={"error": {"message": "Download error"}})
                return httpx.Response(200, content=payload)
        return httpx.Response(404)

    drive = GoogleDriveClient(
        oauth,
        transport=httpx.MockTransport(handler),
        max_retries=0,
        retry_base_delay=0.0,
    )
    return oauth, drive


def test_ingest_gdrive_folder_recursive_idempotent_rename_edit_and_delete(
    tmp_path, db_path, fake_store, fake_embedder
):
    root_id = "folder_root_abc123"
    sub_id = "folder_sub_def456"
    state: dict[str, object] = {
        "root_id": root_id,
        "sub_id": sub_id,
        "fail_sub": False,
        "root_children": [
            {"id": "md_file_11111", "name": "notes.md", "mimeType": "text/markdown", "size": "40"},
            {"id": "gdoc_file_222", "name": "Design", "mimeType": "application/vnd.google-apps.document"},
            {"id": "shortcut_1", "name": "Shortcut", "mimeType": SHORTCUT_MIME_TYPE},
            {"id": "big_file_333", "name": "huge.txt", "mimeType": "text/plain", "size": "999999"},
            {"id": sub_id, "name": "Sub", "mimeType": FOLDER_MIME_TYPE},
        ],
        "sub_children": [
            {"id": "pdf_file_4444", "name": "paper.pdf", "mimeType": "application/pdf", "size": "15"},
            {"id": "gsheet_5555", "name": "Budget", "mimeType": "application/vnd.google-apps.spreadsheet"},
        ],
        "contents": {
            "md_file_11111": b"# Notes\n\nInitial Drive markdown content.",
            "gdoc_file_222": b"DOCX_V1",
            "pdf_file_4444": b"%PDF-1.4 v1",
            "gsheet_5555": b"XLSX_V1",
        },
    }
    docling = _FakeDoclingConverter(
        {
            "Design.docx": DoclingConversionResult(
                pages=(ExtractedPage(page_no=1, text="# Design\n\nGoogle Doc exported body."),),
                full_text="# Design\n\nGoogle Doc exported body.",
                parser_key="docling:ocr=0,lang=-,table=1",
            ),
            "paper.pdf": DoclingConversionResult(
                pages=(ExtractedPage(page_no=1, text="# Paper\n\nSubfolder PDF text."),),
                full_text="# Paper\n\nSubfolder PDF text.",
                parser_key="docling:ocr=0,lang=-,table=1",
            ),
            "Budget.xlsx": DoclingConversionResult(
                pages=(ExtractedPage(page_no=1, text="# Budget\n\nQ1 total 100."),),
                full_text="# Budget\n\nQ1 total 100.",
                parser_key="docling:ocr=0,lang=-,table=1",
            ),
        }
    )

    oauth, drive = _make_drive_client(tmp_path, state)
    try:
        # 1. Initial full recursive ingest.
        first = ingest_gdrive_folder(
            f"https://drive.google.com/drive/folders/{root_id}?usp=sharing",
            db_path,
            chunk_store=fake_store,
            drive_client=drive,
            embedder=fake_embedder,
            max_bytes=1000,
            docling_client=docling,
            docling_config=DoclingConfig(),
        )
        assert first.root == f"gdrive://{root_id}"
        assert first.counts["new"] == 4
        assert first.counts["rejected"] == 1
        assert first.counts["skipped"] == 1
        assert first.total_passages == 4
        assert len(docling.calls) == 3

        corpus_id = ids.corpus_id(f"gdrive://{root_id}")
        md_doc_id = ids.doc_id(corpus_id, "gdrive:md_file_11111")
        doc_doc_id = ids.doc_id(corpus_id, "gdrive:gdoc_file_222")

        conn = storage.connect(db_path)
        try:
            md_state = storage.get_document(conn, md_doc_id)
            assert md_state is not None
            assert md_state.external_id == "md_file_11111"
            assert md_state.source_path == "notes.md"
        finally:
            conn.close()

        # Verify retrieval works directly with gdrive://<folder_id> root URI.
        ret = retrieve_chunks(
            "Google Doc exported",
            db_path,
            chunk_store=fake_store,
            embedder=fake_embedder,
            root_path=f"gdrive://{root_id}",
            k=3,
        )
        assert ret.corpus.root_path == f"gdrive://{root_id}"
        assert len(ret.hits) >= 1

        # 2. Idempotent re-sync skips Docling and embedding completely.
        embed_calls_before_second = len(fake_embedder.calls)
        second = ingest_gdrive_folder(
            root_id,
            db_path,
            chunk_store=fake_store,
            drive_client=drive,
            embedder=fake_embedder,
            max_bytes=1000,
            docling_client=docling,
            docling_config=DoclingConfig(),
        )
        assert second.counts["unchanged"] == 4
        assert len(docling.calls) == 3
        assert len(fake_embedder.calls) == embed_calls_before_second

        # 3. Move & rename notes.md + edit Design content; verify doc_id stays identical.
        state["root_children"] = [
            {"id": "gdoc_file_222", "name": "Design", "mimeType": "application/vnd.google-apps.document"},
            {"id": "big_file_333", "name": "huge.txt", "mimeType": "text/plain", "size": "999999"},
            {"id": sub_id, "name": "Sub", "mimeType": FOLDER_MIME_TYPE},
        ]
        state["sub_children"] = [
            {"id": "md_file_11111", "name": "renamed-notes.md", "mimeType": "text/markdown", "size": "40"},
            {"id": "pdf_file_4444", "name": "paper.pdf", "mimeType": "application/pdf", "size": "15"},
            {"id": "gsheet_5555", "name": "Budget", "mimeType": "application/vnd.google-apps.spreadsheet"},
        ]
        state["contents"]["gdoc_file_222"] = b"DOCX_V2"  # type: ignore[index]
        docling._responses["Design.docx"] = DoclingConversionResult(
            pages=(ExtractedPage(page_no=1, text="# Design v2\n\nUpdated Google Doc body."),),
            full_text="# Design v2\n\nUpdated Google Doc body.",
            parser_key="docling:ocr=0,lang=-,table=1",
        )

        third = ingest_gdrive_folder(
            root_id,
            db_path,
            chunk_store=fake_store,
            drive_client=drive,
            embedder=fake_embedder,
            max_bytes=1000,
            docling_client=docling,
            docling_config=DoclingConfig(),
        )
        assert third.counts["updated"] == 2
        assert third.counts["unchanged"] == 2
        assert third.total_passages == 4

        conn = storage.connect(db_path)
        try:
            renamed = storage.get_document(conn, md_doc_id)
            assert renamed is not None
            assert renamed.source_path == "Sub/renamed-notes.md"
            total_docs, records = storage.list_documents(conn, corpus_id=corpus_id)
            assert total_docs == 4
            assert any(r.doc_id == doc_doc_id for r in records)
        finally:
            conn.close()
        assert fake_store.current_passages(md_doc_id)[0].source_path == "Sub/renamed-notes.md"

        # 4. Partial subfolder failure does NOT delete active files in that subfolder.
        state["fail_sub"] = True
        fourth = ingest_gdrive_folder(
            root_id,
            db_path,
            chunk_store=fake_store,
            drive_client=drive,
            embedder=fake_embedder,
            max_bytes=1000,
            docling_client=docling,
            docling_config=DoclingConfig(),
        )
        assert fourth.counts["failed"] == 1
        assert fourth.counts["removed"] == 0
        assert fourth.exit_code == 1

        # 5. Complete traversal removes deleted file (Budget.xlsx).
        state["fail_sub"] = False
        state["sub_children"] = [
            {"id": "md_file_11111", "name": "renamed-notes.md", "mimeType": "text/markdown", "size": "40"},
            {"id": "pdf_file_4444", "name": "paper.pdf", "mimeType": "application/pdf", "size": "15"},
        ]
        fifth = ingest_gdrive_folder(
            root_id,
            db_path,
            chunk_store=fake_store,
            drive_client=drive,
            embedder=fake_embedder,
            max_bytes=1000,
            docling_client=docling,
            docling_config=DoclingConfig(),
        )
        assert fifth.counts["removed"] == 1
        assert fifth.counts["rejected"] == 1
        assert fifth.total_passages == 3
        assert fifth.exit_code == 1
    finally:
        drive.close()
        oauth.close()


@pytest.mark.parametrize("bad_input", ["not-valid", "https://example.com/folders/1234567890"])
def test_ingest_gdrive_folder_rejects_invalid_folder_identifier(tmp_path, db_path, fake_store, bad_input):
    cfg = GoogleDriveConfig(client_id="c", client_secret="s", token_path=tmp_path / "tok.json")
    oauth = GoogleOAuthClient(cfg)
    drive = GoogleDriveClient(oauth)
    try:
        with pytest.raises(ValueError):
            ingest_gdrive_folder(bad_input, db_path, chunk_store=fake_store, drive_client=drive)
    finally:
        drive.close()
        oauth.close()
