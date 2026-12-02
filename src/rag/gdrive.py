"""Google OAuth 2.0 (PKCE) and Google Drive v3 REST client."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from rag.config import GoogleDriveConfig
from rag.discovery import is_supported_filename
from rag.normalize import RejectedInput

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
GOOGLE_DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"

FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
SHORTCUT_MIME_TYPE = "application/vnd.google-apps.shortcut"

NATIVE_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".docx",
    ),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".pptx",
    ),
}

NATIVE_IMAGE_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.drawing": ("image/png", ".png"),
}

MIME_TO_EXTENSION: dict[str, str] = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "text/x-markdown": ".md",
    "text/csv": ".csv",
    "text/html": ".html",
    "application/xhtml+xml": ".xhtml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/tiff": ".tiff",
    "image/bmp": ".bmp",
    "image/webp": ".webp",
}

_FOLDER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
_FOLDER_URL_PATH_PATTERN = re.compile(r"/folders/([A-Za-z0-9_-]+)")
_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_TOKEN_EXPIRY_SKEW_SECONDS = 60.0
_LIST_PAGE_SIZE = 1000
_STREAM_CHUNK_BYTES = 64 * 1024


class GoogleDriveError(Exception):
    """Base error for Google OAuth and Drive API failures."""


class GoogleAuthRequiredError(GoogleDriveError):
    """Raised when Google Drive OAuth authentication is missing or expired."""


class GoogleDriveAPIError(GoogleDriveError):
    """Raised when Google Drive REST API returns an unexpected error."""


@dataclass(frozen=True)
class OAuthToken:
    """Persisted single-operator Google OAuth credential state."""

    access_token: str = field(repr=False)
    refresh_token: str = field(default="", repr=False)
    expires_at: float = 0.0
    scope: str = GOOGLE_DRIVE_SCOPE
    account_email: str | None = None
    account_name: str | None = None
    updated_at: str = ""

    def is_expired(self, *, now: float | None = None, skew_seconds: float = _TOKEN_EXPIRY_SKEW_SECONDS) -> bool:
        current = time.time() if now is None else now
        return current >= (self.expires_at - skew_seconds)


@dataclass(frozen=True)
class GoogleDriveAuthStatus:
    """Public non-secret OAuth status summary for API and CLI inspection."""

    configured: bool
    connected: bool
    account_email: str | None
    account_name: str | None
    redirect_uri: str
    scopes: tuple[str, ...] = (GOOGLE_DRIVE_SCOPE,)


@dataclass(frozen=True)
class DriveFolderItem:
    """Folder entry returned by Drive metadata or folder-browsing queries."""

    id: str
    name: str
    modified_time: str | None = None


@dataclass(frozen=True)
class DriveFileEntry:
    """Supported Drive file discovered inside a folder hierarchy."""

    file_id: str
    name: str
    source_path: str
    mime_type: str
    export_mime_type: str | None
    effective_filename: str
    size: int | None = None
    modified_time: str | None = None
    md5_checksum: str | None = None


@dataclass
class DriveDiscoveryResult:
    """Files discovered recursively under a root Google Drive folder."""

    folder_id: str
    folder_name: str
    files: list[DriveFileEntry] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """True when all reachable folders were listed without API errors."""
        return not self.errors


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _validate_folder_token(candidate: str) -> str:
    cleaned = candidate.strip()
    if cleaned == "root" or _FOLDER_ID_PATTERN.match(cleaned):
        return cleaned
    raise ValueError(f"invalid Google Drive folder ID or URL: {candidate!r}")


def parse_folder_id(raw: str) -> str:
    """Extract and validate a Google Drive folder ID from a raw ID or Drive URL."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("Google Drive folder ID or URL must not be empty")

    if text.startswith("gdrive://"):
        return _validate_folder_token(text[len("gdrive://") :].strip("/"))

    if "://" in text:
        parsed = urlparse(text)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"invalid Google Drive folder URL: {raw!r}")
        if "drive.google.com" not in parsed.netloc.lower():
            raise ValueError(f"URL is not a Google Drive link: {raw!r}")

        match = _FOLDER_URL_PATH_PATTERN.search(parsed.path)
        if match:
            return _validate_folder_token(match.group(1))

        query_id = parse_qs(parsed.query).get("id")
        if query_id and query_id[0]:
            return _validate_folder_token(query_id[0])

        raise ValueError(f"could not find a folder ID in Google Drive URL: {raw!r}")

    return _validate_folder_token(text)


def _sanitize_segment(raw: str, *, fallback: str) -> str:
    cleaned = "".join(
        "_" if ch in {"/", "\\"} else ch
        for ch in raw
        if ord(ch) >= 32 and ch != "\x7f"
    ).strip()
    if cleaned in {"", ".", ".."}:
        return fallback
    return cleaned


def _disambiguate_relative_path(rel_path: str, file_id: str) -> str:
    posix = Path(rel_path)
    stem = posix.stem
    suffix = posix.suffix
    tagged_name = f"{stem} [{file_id[:8]}]{suffix}"
    if str(posix.parent) == ".":
        return tagged_name
    return (posix.parent / tagged_name).as_posix()


def _escape_query_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _extract_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return text[:300] if text else f"HTTP {response.status_code}"

    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            msg = err.get("message")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()
        elif isinstance(err, str) and err.strip():
            desc = payload.get("error_description")
            if isinstance(desc, str) and desc.strip():
                return f"{err.strip()}: {desc.strip()}"
            return err.strip()
        msg = payload.get("message")
        if isinstance(msg, str) and msg.strip():
            return msg.strip()
    return f"HTTP {response.status_code}"


class OAuthTokenStore:
    """Atomic local persistence for single-operator Google OAuth credentials."""

    def __init__(self, token_path: Path) -> None:
        self.token_path = token_path

    def load(self) -> OAuthToken | None:
        if not self.token_path.is_file():
            return None
        try:
            data = json.loads(self.token_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GoogleAuthRequiredError(f"unreadable Google OAuth token file: {exc}") from exc
        if not isinstance(data, dict):
            return None
        access_token = str(data.get("access_token") or "")
        refresh_token = str(data.get("refresh_token") or "")
        if not access_token and not refresh_token:
            return None
        return OAuthToken(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=float(data.get("expires_at") or 0.0),
            scope=str(data.get("scope") or GOOGLE_DRIVE_SCOPE),
            account_email=data.get("account_email") if isinstance(data.get("account_email"), str) else None,
            account_name=data.get("account_name") if isinstance(data.get("account_name"), str) else None,
            updated_at=str(data.get("updated_at") or ""),
        )

    def save(self, token: OAuthToken) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "access_token": token.access_token,
            "refresh_token": token.refresh_token,
            "expires_at": token.expires_at,
            "scope": token.scope,
            "account_email": token.account_email,
            "account_name": token.account_name,
            "updated_at": token.updated_at or _utc_now(),
        }
        fd, tmp_name = tempfile.mkstemp(prefix=".gdrive_token_", suffix=".tmp", dir=str(self.token_path.parent))
        tmp_path = Path(tmp_name)
        try:
            os.chmod(tmp_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, sort_keys=True)
                handle.write("\n")
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self.token_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    def delete(self) -> None:
        if self.token_path.exists():
            self.token_path.unlink(missing_ok=True)


@dataclass
class _PendingAuthState:
    code_verifier: str
    expires_at: float


class OAuthStateStore:
    """In-memory single-use PKCE state store with expiration."""

    def __init__(self, *, ttl_seconds: float = 600.0, max_entries: int = 128) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._pending: dict[str, _PendingAuthState] = {}

    def issue(self) -> tuple[str, str, str]:
        """Return ``(state, code_verifier, code_challenge_s256)``."""
        now = time.monotonic()
        state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")

        with self._lock:
            self._prune_expired_locked(now)
            while len(self._pending) >= self._max_entries:
                oldest_key = next(iter(self._pending))
                del self._pending[oldest_key]
            self._pending[state] = _PendingAuthState(
                code_verifier=code_verifier,
                expires_at=now + self._ttl_seconds,
            )
        return state, code_verifier, code_challenge

    def consume(self, state: str) -> str | None:
        """Validate and consume ``state`` once, returning ``code_verifier`` or None."""
        now = time.monotonic()
        with self._lock:
            self._prune_expired_locked(now)
            entry = self._pending.pop(state, None)
            if entry is None or entry.expires_at < now:
                return None
            return entry.code_verifier

    def _prune_expired_locked(self, now: float) -> None:
        expired = [key for key, item in self._pending.items() if item.expires_at < now]
        for key in expired:
            del self._pending[key]


class GoogleOAuthClient:
    """Manages Google OAuth 2.0 authorization, code exchange, refresh, and disconnect."""

    def __init__(
        self,
        config: GoogleDriveConfig,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config
        self.token_store = OAuthTokenStore(config.token_path)
        self._client = httpx.Client(timeout=config.timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def status(self) -> GoogleDriveAuthStatus:
        token: OAuthToken | None = None
        if self.config.token_path.is_file():
            try:
                token = self.token_store.load()
            except GoogleAuthRequiredError:
                token = None
        connected = token is not None and bool(token.access_token or token.refresh_token)
        scopes = tuple(token.scope.split()) if token and token.scope else (GOOGLE_DRIVE_SCOPE,)
        return GoogleDriveAuthStatus(
            configured=self.config.is_configured,
            connected=connected,
            account_email=token.account_email if token else None,
            account_name=token.account_name if token else None,
            redirect_uri=self.config.redirect_uri,
            scopes=scopes,
        )

    def build_authorization_url(
        self,
        state_store: OAuthStateStore,
        *,
        redirect_uri: str | None = None,
    ) -> tuple[str, str]:
        self.config.require_configured()
        resolved_redirect = (redirect_uri or self.config.redirect_uri).strip()
        state, _, code_challenge = state_store.issue()
        params = {
            "client_id": self.config.client_id,
            "redirect_uri": resolved_redirect,
            "response_type": "code",
            "scope": GOOGLE_DRIVE_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", state

    def exchange_code(
        self,
        code: str,
        state: str,
        state_store: OAuthStateStore,
        *,
        redirect_uri: str | None = None,
    ) -> OAuthToken:
        self.config.require_configured()
        code_verifier = state_store.consume(state)
        if code_verifier is None:
            raise ValueError("invalid or expired OAuth state")
        if not code or not code.strip():
            raise ValueError("missing authorization code")

        resolved_redirect = (redirect_uri or self.config.redirect_uri).strip()
        try:
            response = self._client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "code": code.strip(),
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": resolved_redirect,
                },
            )
        except httpx.HTTPError as exc:
            raise GoogleDriveAPIError(f"Google OAuth token exchange failed: {type(exc).__name__}: {exc}") from exc

        if response.status_code >= 400:
            raise GoogleDriveAPIError(f"Google OAuth token exchange failed: {_extract_error_message(response)}")

        payload = response.json()
        access_token = str(payload.get("access_token") or "")
        if not access_token:
            raise GoogleDriveAPIError("Google OAuth token response omitted access_token")

        existing = self.token_store.load() if self.config.token_path.is_file() else None
        refresh_token = str(payload.get("refresh_token") or "") or (existing.refresh_token if existing else "")
        expires_in = float(payload.get("expires_in") or 3600)
        scope = str(payload.get("scope") or GOOGLE_DRIVE_SCOPE)

        email, name = self._fetch_user_info(access_token)
        token = OAuthToken(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=time.time() + expires_in,
            scope=scope,
            account_email=email or (existing.account_email if existing else None),
            account_name=name or (existing.account_name if existing else None),
            updated_at=_utc_now(),
        )
        self.token_store.save(token)
        return token

    def refresh_access_token(self, token: OAuthToken) -> OAuthToken:
        self.config.require_configured()
        if not token.refresh_token:
            raise GoogleAuthRequiredError("Google Drive refresh token is missing; please reconnect Google Drive")

        try:
            response = self._client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "refresh_token": token.refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        except httpx.HTTPError as exc:
            raise GoogleDriveAPIError(f"Google OAuth token refresh failed: {type(exc).__name__}: {exc}") from exc

        if response.status_code in {400, 401}:
            raise GoogleAuthRequiredError(
                f"Google Drive authorization expired ({_extract_error_message(response)}); please reconnect"
            )
        if response.status_code >= 400:
            raise GoogleDriveAPIError(f"Google OAuth token refresh failed: {_extract_error_message(response)}")

        payload = response.json()
        access_token = str(payload.get("access_token") or "")
        if not access_token:
            raise GoogleDriveAPIError("Google OAuth refresh response omitted access_token")

        expires_in = float(payload.get("expires_in") or 3600)
        refreshed = OAuthToken(
            access_token=access_token,
            refresh_token=str(payload.get("refresh_token") or "") or token.refresh_token,
            expires_at=time.time() + expires_in,
            scope=str(payload.get("scope") or token.scope or GOOGLE_DRIVE_SCOPE),
            account_email=token.account_email,
            account_name=token.account_name,
            updated_at=_utc_now(),
        )
        self.token_store.save(refreshed)
        return refreshed

    def get_valid_access_token(self, *, force_refresh: bool = False) -> str:
        token = self.token_store.load()
        if token is None:
            raise GoogleAuthRequiredError("Google Drive is not connected; authorize OAuth first")
        if not force_refresh and token.access_token and not token.is_expired():
            return token.access_token
        refreshed = self.refresh_access_token(token)
        return refreshed.access_token

    def disconnect(self) -> None:
        token: OAuthToken | None = None
        if self.config.token_path.is_file():
            try:
                token = self.token_store.load()
            except GoogleAuthRequiredError:
                token = None
        try:
            revoke_target = (token.refresh_token or token.access_token) if token else ""
            if revoke_target:
                try:
                    self._client.post(GOOGLE_REVOKE_URL, params={"token": revoke_target})
                except httpx.HTTPError:
                    # Best-effort revocation; local credential removal still completes.
                    pass
        finally:
            self.token_store.delete()

    def _fetch_user_info(self, access_token: str) -> tuple[str | None, str | None]:
        try:
            response = self._client.get(
                f"{GOOGLE_DRIVE_API_BASE}/about",
                params={"fields": "user(emailAddress,displayName)"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code >= 400:
                return None, None
            user = response.json().get("user")
            if not isinstance(user, dict):
                return None, None
            email = user.get("emailAddress")
            name = user.get("displayName")
            return (
                email.strip() if isinstance(email, str) and email.strip() else None,
                name.strip() if isinstance(name, str) and name.strip() else None,
            )
        except (httpx.HTTPError, ValueError):
            return None, None


class GoogleDriveClient:
    """Google Drive v3 REST client for folder browsing, recursive discovery, and export."""

    def __init__(
        self,
        oauth: GoogleOAuthClient,
        *,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 3,
        retry_base_delay: float = 0.25,
    ) -> None:
        self.oauth = oauth
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        has_refreshed = False
        force_refresh = False
        attempt = 0
        while True:
            token = self.oauth.get_valid_access_token(force_refresh=force_refresh)
            force_refresh = False
            try:
                response = self._client.request(
                    method,
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {token}"},
                )
            except httpx.HTTPError as exc:
                if method == "GET" and attempt < self._max_retries:
                    attempt += 1
                    self._sleep_backoff(attempt)
                    continue
                raise GoogleDriveAPIError(f"Google Drive request failed: {type(exc).__name__}: {exc}") from exc

            if response.status_code == 401 and not has_refreshed:
                has_refreshed = True
                force_refresh = True
                continue
            if response.status_code == 401:
                raise GoogleAuthRequiredError("Google Drive authorization failed; please reconnect Google Drive")

            if method == "GET" and response.status_code in _RETRYABLE_STATUS_CODES and attempt < self._max_retries:
                attempt += 1
                self._sleep_backoff(attempt, response=response)
                continue

            if response.status_code >= 400:
                raise GoogleDriveAPIError(
                    f"Google Drive API error ({response.status_code}): {_extract_error_message(response)}"
                )
            return response

    def _sleep_backoff(self, attempt: int, *, response: httpx.Response | None = None) -> None:
        if self._retry_base_delay <= 0:
            return
        delay = self._retry_base_delay * (2 ** (attempt - 1))
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = min(max(float(retry_after), delay), 10.0)
                except ValueError:
                    pass
        time.sleep(delay)

    def get_folder_metadata(self, folder_id: str) -> DriveFolderItem:
        response = self._request(
            "GET",
            f"{GOOGLE_DRIVE_API_BASE}/files/{folder_id}",
            params={
                "fields": "id,name,mimeType,trashed,modifiedTime",
                "supportsAllDrives": "true",
            },
        )
        payload = response.json()
        if payload.get("trashed"):
            raise ValueError(f"Google Drive folder is trashed: {folder_id}")
        if payload.get("mimeType") != FOLDER_MIME_TYPE:
            raise ValueError(f"Google Drive item is not a folder: {folder_id}")
        return DriveFolderItem(
            id=str(payload["id"]),
            name=str(payload.get("name") or folder_id),
            modified_time=payload.get("modifiedTime"),
        )

    def list_folders(
        self,
        *,
        parent_id: str | None = None,
        query: str | None = None,
        page_token: str | None = None,
        page_size: int = 50,
    ) -> tuple[list[DriveFolderItem], str | None]:
        clauses = [f"mimeType = '{FOLDER_MIME_TYPE}'", "trashed = false"]
        if parent_id is not None and parent_id.strip():
            safe_parent = parse_folder_id(parent_id)
            clauses.append(f"'{_escape_query_literal(safe_parent)}' in parents")
        if query is not None and query.strip():
            clauses.append(f"name contains '{_escape_query_literal(query.strip())}'")

        params: dict[str, Any] = {
            "q": " and ".join(clauses),
            "fields": "nextPageToken,files(id,name,modifiedTime)",
            "orderBy": "folder,name",
            "pageSize": max(1, min(page_size, 200)),
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
        }
        if page_token:
            params["pageToken"] = page_token

        payload = self._request("GET", f"{GOOGLE_DRIVE_API_BASE}/files", params=params).json()
        folders = [
            DriveFolderItem(
                id=str(item["id"]),
                name=str(item.get("name") or item["id"]),
                modified_time=item.get("modifiedTime"),
            )
            for item in payload.get("files", [])
            if isinstance(item, dict) and item.get("id")
        ]
        next_token = payload.get("nextPageToken")
        return folders, str(next_token) if isinstance(next_token, str) and next_token else None

    def discover_folder(
        self,
        folder_id: str,
        *,
        include_images: bool = False,
    ) -> DriveDiscoveryResult:
        resolved_root = parse_folder_id(folder_id)
        root_meta = self.get_folder_metadata(resolved_root)
        result = DriveDiscoveryResult(folder_id=root_meta.id, folder_name=root_meta.name)

        queue: deque[tuple[str, tuple[str, ...]]] = deque([(root_meta.id, ())])
        visited_folders: set[str] = {root_meta.id}
        used_paths: set[str] = set()

        export_table = dict(NATIVE_EXPORT_MAP)
        if include_images:
            export_table.update(NATIVE_IMAGE_EXPORT_MAP)

        while queue:
            current_id, prefix_parts = queue.popleft()
            folder_label = "/".join(prefix_parts) or "."
            try:
                children = self._list_direct_children(current_id)
            except GoogleAuthRequiredError:
                raise
            except GoogleDriveError as exc:
                result.errors.append((folder_label, f"cannot list folder: {exc}"))
                continue

            # Deterministic ordering within each folder across runs.
            children.sort(key=lambda item: (str(item.get("name") or ""), str(item.get("id") or "")))
            for item in children:
                item_id = str(item.get("id") or "").strip()
                if not item_id:
                    continue
                mime_type = str(item.get("mimeType") or "").strip()
                raw_name = str(item.get("name") or item_id)
                safe_name = _sanitize_segment(raw_name, fallback=item_id)
                rel_base = "/".join((*prefix_parts, safe_name))

                if mime_type == FOLDER_MIME_TYPE:
                    if item_id not in visited_folders:
                        visited_folders.add(item_id)
                        queue.append((item_id, (*prefix_parts, safe_name)))
                    continue

                if mime_type == SHORTCUT_MIME_TYPE:
                    result.skipped.append((rel_base, "google drive shortcut"))
                    continue

                export_spec = export_table.get(mime_type)
                if export_spec is not None:
                    export_mime, export_ext = export_spec
                    effective_name = safe_name if safe_name.lower().endswith(export_ext) else f"{safe_name}{export_ext}"
                    candidate_path = "/".join((*prefix_parts, effective_name))
                else:
                    export_mime = None
                    effective_name = safe_name
                    if not is_supported_filename(effective_name, include_images=include_images):
                        inferred_ext = MIME_TO_EXTENSION.get(mime_type)
                        if inferred_ext and is_supported_filename(
                            f"{safe_name}{inferred_ext}", include_images=include_images
                        ):
                            effective_name = f"{safe_name}{inferred_ext}"
                        else:
                            result.skipped.append((rel_base, f"unsupported mimeType: {mime_type or 'unknown'}"))
                            continue
                    candidate_path = "/".join((*prefix_parts, effective_name))

                unique_path = candidate_path
                if unique_path in used_paths:
                    unique_path = _disambiguate_relative_path(candidate_path, item_id)
                used_paths.add(unique_path)

                raw_size = item.get("size")
                parsed_size: int | None = None
                if raw_size is not None:
                    try:
                        parsed_size = int(raw_size)
                    except (TypeError, ValueError):
                        parsed_size = None

                result.files.append(
                    DriveFileEntry(
                        file_id=item_id,
                        name=raw_name,
                        source_path=unique_path,
                        mime_type=mime_type,
                        export_mime_type=export_mime,
                        effective_filename=Path(unique_path).name,
                        size=parsed_size,
                        modified_time=item.get("modifiedTime"),
                        md5_checksum=item.get("md5Checksum"),
                    )
                )

        result.files.sort(key=lambda entry: entry.source_path)
        result.skipped.sort()
        return result

    def _list_direct_children(self, folder_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page_token: str | None = None
        query = f"'{_escape_query_literal(folder_id)}' in parents and trashed = false"
        while True:
            params: dict[str, Any] = {
                "q": query,
                "fields": "nextPageToken,files(id,name,mimeType,size,modifiedTime,md5Checksum)",
                "pageSize": _LIST_PAGE_SIZE,
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            }
            if page_token:
                params["pageToken"] = page_token
            payload = self._request("GET", f"{GOOGLE_DRIVE_API_BASE}/files", params=params).json()
            for entry in payload.get("files", []):
                if isinstance(entry, dict):
                    items.append(entry)
            next_token = payload.get("nextPageToken")
            if not isinstance(next_token, str) or not next_token:
                break
            page_token = next_token
        return items

    def download_file_bytes(self, entry: DriveFileEntry, *, max_bytes: int) -> bytes:
        """Download or export a Drive file while enforcing ``max_bytes``."""
        if entry.size is not None and entry.size > max_bytes:
            raise RejectedInput(f"file exceeds size limit (> {max_bytes} bytes)")

        if entry.export_mime_type is not None:
            url = f"{GOOGLE_DRIVE_API_BASE}/files/{entry.file_id}/export"
            params: dict[str, Any] = {"mimeType": entry.export_mime_type}
        else:
            url = f"{GOOGLE_DRIVE_API_BASE}/files/{entry.file_id}"
            params = {"alt": "media", "supportsAllDrives": "true"}

        has_refreshed = False
        force_refresh = False
        attempt = 0
        while True:
            token = self.oauth.get_valid_access_token(force_refresh=force_refresh)
            force_refresh = False
            try:
                with self._client.stream(
                    "GET",
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {token}"},
                ) as response:
                    if response.status_code == 401 and not has_refreshed:
                        has_refreshed = True
                        force_refresh = True
                        continue
                    if response.status_code == 401:
                        raise GoogleAuthRequiredError(
                            "Google Drive authorization failed; please reconnect Google Drive"
                        )
                    if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self._max_retries:
                        attempt += 1
                        self._sleep_backoff(attempt, response=response)
                        continue
                    if response.status_code >= 400:
                        response.read()
                        raise GoogleDriveAPIError(
                            f"Google Drive download error ({response.status_code}): {_extract_error_message(response)}"
                        )

                    buffer = bytearray()
                    for chunk in response.iter_bytes(chunk_size=_STREAM_CHUNK_BYTES):
                        if not chunk:
                            continue
                        if len(buffer) + len(chunk) > max_bytes:
                            raise RejectedInput(f"file exceeds size limit (> {max_bytes} bytes)")
                        buffer.extend(chunk)
                    return bytes(buffer)
            except RejectedInput:
                raise
            except (GoogleAuthRequiredError, GoogleDriveAPIError):
                raise
            except httpx.HTTPError as exc:
                if attempt < self._max_retries:
                    attempt += 1
                    self._sleep_backoff(attempt)
                    continue
                raise GoogleDriveAPIError(f"Google Drive download failed: {type(exc).__name__}: {exc}") from exc
