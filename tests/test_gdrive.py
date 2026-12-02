from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from rag.config import GoogleDriveConfig
from rag.gdrive import (
    FOLDER_MIME_TYPE,
    GOOGLE_DRIVE_SCOPE,
    SHORTCUT_MIME_TYPE,
    DriveFileEntry,
    GoogleAuthRequiredError,
    GoogleDriveAPIError,
    GoogleDriveClient,
    GoogleOAuthClient,
    OAuthStateStore,
    OAuthToken,
    parse_folder_id,
)
from rag.normalize import RejectedInput


def _make_config(tmp_path) -> GoogleDriveConfig:
    return GoogleDriveConfig(
        client_id="client-id-123.apps.googleusercontent.com",
        client_secret="client-secret-xyz",
        redirect_uri="http://localhost:3000/api/v1/connectors/gdrive/auth/callback",
        frontend_redirect_url="http://localhost:3000/knowledge",
        token_path=tmp_path / "gdrive_oauth_token.json",
        timeout=10.0,
    )


def test_parse_folder_id_supports_raw_ids_uris_and_urls():
    assert parse_folder_id("root") == "root"
    assert parse_folder_id("1AbCdEfGhIjKlMnOpQr") == "1AbCdEfGhIjKlMnOpQr"
    assert parse_folder_id("gdrive://1AbCdEfGhIjKlMnOpQr") == "1AbCdEfGhIjKlMnOpQr"
    assert (
        parse_folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQr?usp=sharing")
        == "1AbCdEfGhIjKlMnOpQr"
    )
    assert (
        parse_folder_id("https://drive.google.com/drive/u/2/folders/1AbCdEfGhIjKlMnOpQr")
        == "1AbCdEfGhIjKlMnOpQr"
    )
    assert parse_folder_id("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOpQr") == "1AbCdEfGhIjKlMnOpQr"

    for bad in ("", "   ", "short", "https://example.com/drive/folders/1AbCdEfGhIjKlMnOpQr", "https://drive.google.com/drive/my-drive"):
        with pytest.raises(ValueError):
            parse_folder_id(bad)


def test_oauth_state_store_pkce_single_use_and_expiry():
    store = OAuthStateStore(ttl_seconds=60.0)
    state, verifier, challenge = store.issue()
    expected_challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    assert challenge == expected_challenge
    assert store.consume(state) == verifier
    # Single-use: second consume fails.
    assert store.consume(state) is None
    assert store.consume("unknown-state") is None

    expired_store = OAuthStateStore(ttl_seconds=-1.0)
    expired_state, _, _ = expired_store.issue()
    assert expired_store.consume(expired_state) is None


def test_oauth_exchange_persist_0600_refresh_and_disconnect(tmp_path):
    cfg = _make_config(tmp_path)
    state_store = OAuthStateStore()
    seen_calls: list[tuple[str, str]] = []
    refresh_fail = False

    def handler(request: httpx.Request) -> httpx.Response:
        seen_calls.append((request.method, str(request.url)))
        if str(request.url).startswith("https://oauth2.googleapis.com/token"):
            body = parse_qs(request.content.decode("utf-8"))
            grant_type = body["grant_type"][0]
            if grant_type == "authorization_code":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "access-1",
                        "refresh_token": "refresh-1",
                        "expires_in": 3600,
                        "scope": GOOGLE_DRIVE_SCOPE,
                    },
                )
            if grant_type == "refresh_token":
                if refresh_fail:
                    return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token expired"})
                return httpx.Response(
                    200,
                    json={
                        "access_token": "access-2",
                        "expires_in": 3600,
                    },
                )
        if str(request.url).startswith("https://www.googleapis.com/drive/v3/about"):
            return httpx.Response(
                200,
                json={"user": {"emailAddress": "alice@example.com", "displayName": "Alice"}},
            )
        if str(request.url).startswith("https://oauth2.googleapis.com/revoke"):
            return httpx.Response(200)
        return httpx.Response(404)

    oauth = GoogleOAuthClient(cfg, transport=httpx.MockTransport(handler))
    try:
        assert oauth.status().connected is False
        auth_url, state = oauth.build_authorization_url(state_store)
        parsed = urlparse(auth_url)
        qs = parse_qs(parsed.query)
        assert qs["code_challenge_method"] == ["S256"]
        assert qs["scope"] == [GOOGLE_DRIVE_SCOPE]

        token = oauth.exchange_code("auth-code-1", state, state_store)
        assert token.access_token == "access-1"
        assert token.refresh_token == "refresh-1"
        assert token.account_email == "alice@example.com"
        assert "access-1" not in repr(token)
        assert "refresh-1" not in repr(token)

        mode = stat.S_IMODE(os.stat(cfg.token_path).st_mode)
        assert mode == 0o600

        status = oauth.status()
        assert status.configured is True
        assert status.connected is True
        assert status.account_email == "alice@example.com"

        # Force token expiry and verify refresh preserves existing refresh_token.
        expired = OAuthToken(
            access_token="access-1",
            refresh_token="refresh-1",
            expires_at=time.time() - 10,
            account_email="alice@example.com",
        )
        oauth.token_store.save(expired)
        assert oauth.get_valid_access_token() == "access-2"
        reloaded = oauth.token_store.load()
        assert reloaded is not None
        assert reloaded.refresh_token == "refresh-1"

        # Invalid grant raises GoogleAuthRequiredError.
        refresh_fail = True
        with pytest.raises(GoogleAuthRequiredError, match="invalid_grant"):
            oauth.get_valid_access_token(force_refresh=True)

        # Disconnect revokes and removes file.
        oauth.disconnect()
        assert not cfg.token_path.exists()
        assert oauth.status().connected is False
    finally:
        oauth.close()


def test_discover_folder_recursive_pagination_cycles_shortcuts_and_collisions(tmp_path):
    cfg = _make_config(tmp_path)
    oauth = GoogleOAuthClient(cfg)
    oauth.token_store.save(
        OAuthToken(access_token="valid-token", refresh_token="r1", expires_at=time.time() + 3600)
    )

    root_id = "folder_root_12345"
    sub_id = "folder_sub_67890"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(f"https://www.googleapis.com/drive/v3/files/{root_id}"):
            return httpx.Response(
                200,
                json={"id": root_id, "name": "Research", "mimeType": FOLDER_MIME_TYPE, "trashed": False},
            )
        if url.startswith("https://www.googleapis.com/drive/v3/files"):
            q = parse_qs(urlparse(url).query).get("q", [""])[0]
            page_token = parse_qs(urlparse(url).query).get("pageToken", [""])[0]
            if f"'{root_id}' in parents" in q and not page_token:
                return httpx.Response(
                    200,
                    json={
                        "nextPageToken": "page-2",
                        "files": [
                            {
                                "id": "doc_1111111111",
                                "name": "Design Spec",
                                "mimeType": "application/vnd.google-apps.document",
                            },
                            {
                                "id": "sheet_22222222",
                                "name": "Metrics.xlsx",
                                "mimeType": "application/vnd.google-apps.spreadsheet",
                            },
                            {
                                "id": "shortcut_11111",
                                "name": "Link",
                                "mimeType": SHORTCUT_MIME_TYPE,
                            },
                            {
                                "id": sub_id,
                                "name": "Sub/Folder",
                                "mimeType": FOLDER_MIME_TYPE,
                            },
                        ],
                    },
                )
            if f"'{root_id}' in parents" in q and page_token == "page-2":
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            {
                                "id": "dup_aaaaaaaaaa",
                                "name": "Notes.md",
                                "mimeType": "text/markdown",
                                "size": "120",
                            },
                            {
                                "id": "dup_bbbbbbbbbb",
                                "name": "Notes.md",
                                "mimeType": "text/markdown",
                                "size": "240",
                            },
                            {
                                "id": "bin_1111111111",
                                "name": "archive.zip",
                                "mimeType": "application/zip",
                            },
                        ]
                    },
                )
            if f"'{sub_id}' in parents" in q:
                return httpx.Response(
                    200,
                    json={
                        "files": [
                            # Cycle back to root_id should be ignored.
                            {"id": root_id, "name": "CycleRoot", "mimeType": FOLDER_MIME_TYPE},
                            {
                                "id": "slides_3333333",
                                "name": "Deck",
                                "mimeType": "application/vnd.google-apps.presentation",
                            },
                            {
                                "id": "drawing_444444",
                                "name": "Diagram",
                                "mimeType": "application/vnd.google-apps.drawing",
                            },
                        ]
                    },
                )
        return httpx.Response(404)

    drive = GoogleDriveClient(oauth, transport=httpx.MockTransport(handler), retry_base_delay=0.0)
    try:
        res = drive.discover_folder(root_id, include_images=False)
        assert res.complete is True
        paths = [entry.source_path for entry in res.files]
        assert paths == [
            "Design Spec.docx",
            "Metrics.xlsx",
            "Notes [dup_bbbb].md",
            "Notes.md",
            "Sub_Folder/Deck.pptx",
        ]
        # Drawing skipped when include_images=False; shortcut and zip skipped too.
        skipped_map = dict(res.skipped)
        assert skipped_map["Link"] == "google drive shortcut"
        assert "unsupported mimeType" in skipped_map["archive.zip"]
        assert "unsupported mimeType" in skipped_map["Sub_Folder/Diagram"]

        # With include_images=True, Google Drawing exports as .png.
        res_with_img = drive.discover_folder(root_id, include_images=True)
        assert "Sub_Folder/Diagram.png" in [entry.source_path for entry in res_with_img.files]
    finally:
        drive.close()
        oauth.close()


def test_discover_folder_marks_incomplete_on_subfolder_error(tmp_path):
    cfg = _make_config(tmp_path)
    oauth = GoogleOAuthClient(cfg)
    oauth.token_store.save(
        OAuthToken(access_token="valid-token", refresh_token="r1", expires_at=time.time() + 3600)
    )

    root_id = "folder_root_12345"
    bad_sub = "folder_bad_999999"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(f"https://www.googleapis.com/drive/v3/files/{root_id}"):
            return httpx.Response(
                200,
                json={"id": root_id, "name": "Root", "mimeType": FOLDER_MIME_TYPE, "trashed": False},
            )
        q = parse_qs(urlparse(url).query).get("q", [""])[0]
        if f"'{root_id}' in parents" in q:
            return httpx.Response(
                200,
                json={
                    "files": [
                        {"id": bad_sub, "name": "Restricted", "mimeType": FOLDER_MIME_TYPE},
                        {"id": "ok_file_111111", "name": "ok.txt", "mimeType": "text/plain"},
                    ]
                },
            )
        if f"'{bad_sub}' in parents" in q:
            return httpx.Response(403, json={"error": {"message": "Insufficient permissions"}})
        return httpx.Response(404)

    drive = GoogleDriveClient(oauth, transport=httpx.MockTransport(handler), retry_base_delay=0.0)
    try:
        res = drive.discover_folder(root_id)
        assert res.complete is False
        assert len(res.files) == 1
        assert len(res.errors) == 1
        assert res.errors[0][0] == "Restricted"
    finally:
        drive.close()
        oauth.close()


def test_download_file_bytes_export_retries_401_429_and_enforces_max_bytes(tmp_path):
    cfg = _make_config(tmp_path)
    token_calls = 0
    download_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls, download_calls
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            token_calls += 1
            return httpx.Response(200, json={"access_token": f"token-{token_calls}", "expires_in": 3600})
        if "/export" in url:
            download_calls += 1
            if download_calls == 1:
                return httpx.Response(401, json={"error": {"message": "Invalid Credentials"}})
            if download_calls == 2:
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": {"message": "Rate limit"}})
            return httpx.Response(200, content=b"DOCX_BYTES")
        if "alt=media" in url:
            return httpx.Response(200, content=b"0123456789ABCDEF")
        return httpx.Response(404)

    oauth = GoogleOAuthClient(cfg, transport=httpx.MockTransport(handler))
    oauth.token_store.save(
        OAuthToken(access_token="initial-token", refresh_token="refresh-1", expires_at=time.time() + 3600)
    )
    drive = GoogleDriveClient(
        oauth,
        transport=httpx.MockTransport(handler),
        max_retries=2,
        retry_base_delay=0.0,
    )
    try:
        doc_entry = DriveFileEntry(
            file_id="gdoc_1",
            name="Plan",
            source_path="Plan.docx",
            mime_type="application/vnd.google-apps.document",
            export_mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            effective_filename="Plan.docx",
        )
        data = drive.download_file_bytes(doc_entry, max_bytes=1024)
        assert data == b"DOCX_BYTES"
        assert token_calls == 1
        assert download_calls == 3

        # Declared size exceeds max_bytes -> rejected without network call.
        oversized_meta = DriveFileEntry(
            file_id="big_meta",
            name="big.pdf",
            source_path="big.pdf",
            mime_type="application/pdf",
            export_mime_type=None,
            effective_filename="big.pdf",
            size=999,
        )
        with pytest.raises(RejectedInput, match="size limit"):
            drive.download_file_bytes(oversized_meta, max_bytes=100)

        # Unknown declared size but stream exceeds max_bytes -> rejected while streaming.
        oversized_stream = DriveFileEntry(
            file_id="big_stream",
            name="stream.txt",
            source_path="stream.txt",
            mime_type="text/plain",
            export_mime_type=None,
            effective_filename="stream.txt",
            size=None,
        )
        with pytest.raises(RejectedInput, match="size limit"):
            drive.download_file_bytes(oversized_stream, max_bytes=8)

        # Retry exhaustion raises GoogleDriveAPIError.
        def always_503(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={"error": {"message": "Unavailable"}})

        bad_drive = GoogleDriveClient(
            oauth,
            transport=httpx.MockTransport(always_503),
            max_retries=1,
            retry_base_delay=0.0,
        )
        try:
            with pytest.raises(GoogleDriveAPIError, match="503"):
                bad_drive.list_folders()
        finally:
            bad_drive.close()
    finally:
        drive.close()
        oauth.close()


def test_list_folders_supports_query_and_pagination(tmp_path):
    cfg = _make_config(tmp_path)
    oauth = GoogleOAuthClient(cfg)
    oauth.token_store.save(
        OAuthToken(access_token="valid-token", refresh_token="r1", expires_at=time.time() + 3600)
    )

    def handler(request: httpx.Request) -> httpx.Response:
        qs = parse_qs(urlparse(str(request.url)).query)
        q = qs.get("q", [""])[0]
        assert "mimeType = 'application/vnd.google-apps.folder'" in q
        assert "'root' in parents" in q
        assert "name contains 'Papers'" in q
        return httpx.Response(
            200,
            json={
                "nextPageToken": "next-tok",
                "files": [
                    {"id": "f1111111111", "name": "Papers 2026", "modifiedTime": "2026-12-01T00:00:00Z"},
                ],
            },
        )

    drive = GoogleDriveClient(oauth, transport=httpx.MockTransport(handler), retry_base_delay=0.0)
    try:
        items, next_tok = drive.list_folders(parent_id="root", query="Papers")
        assert len(items) == 1
        assert items[0].id == "f1111111111"
        assert items[0].name == "Papers 2026"
        assert next_tok == "next-tok"
    finally:
        drive.close()
        oauth.close()


def test_corrupt_token_file_raises_auth_required(tmp_path):
    cfg = _make_config(tmp_path)
    cfg.token_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.token_path.write_text("{not-json", encoding="utf-8")
    oauth = GoogleOAuthClient(cfg)
    try:
        with pytest.raises(GoogleAuthRequiredError):
            oauth.get_valid_access_token()
    finally:
        oauth.close()
        assert json.loads(json.dumps({"ok": True}))["ok"] is True
