"""Runtime configuration loaded from environment variables and `.env`."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_OPENSEARCH_URL = "https://localhost:9200"
DEFAULT_OPENSEARCH_USERNAME = "admin"
DEFAULT_OPENSEARCH_INDEX = "rag_chunks"
DEFAULT_EMBEDDING_MODEL = "qwen3-embedding:4b-q8_0"
DEFAULT_EMBEDDING_DIM = 2560
DEFAULT_EMBEDDING_BATCH_SIZE = 64
MAX_EMBEDDING_BATCH_SIZE = 256
DEFAULT_EMBEDDING_TIMEOUT = 120.0
DEFAULT_LLM_TIMEOUT = 120.0
DEFAULT_LLM_TEMPERATURE = 0.0
DEFAULT_LLM_MAX_TOKENS = 1024
DEFAULT_DOCLING_URL = "http://127.0.0.1:5001"
DEFAULT_DOCLING_TIMEOUT = 300.0
DEFAULT_DOCLING_OCR_LANGUAGES = ("vi", "en")
DEFAULT_API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 8000
DEFAULT_CORS_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")
DEFAULT_UPLOAD_DIR = Path("data/uploads")
DEFAULT_GOOGLE_OAUTH_REDIRECT_URI = "http://localhost:3000/api/v1/connectors/gdrive/auth/callback"
DEFAULT_GOOGLE_OAUTH_FRONTEND_REDIRECT = "http://localhost:3000/knowledge"
DEFAULT_GOOGLE_OAUTH_TOKEN_PATH = Path("data/gdrive_oauth_token.json")
DEFAULT_GOOGLE_DRIVE_TIMEOUT = 60.0


class ConfigError(Exception):
    """Raised when required configuration or environment values are invalid."""


def load_env(dotenv_path: Path | None = None) -> None:
    """Load variables from `.env` without overriding existing environment variables."""
    if dotenv_path is not None:
        load_dotenv(dotenv_path=dotenv_path, override=False)
    else:
        load_dotenv(override=False)


def _parse_bool(raw: str | None, default: bool, name: str) -> bool:
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean (true/false), got {raw!r}")


def _parse_int(raw: str | None, default: int, name: str, *, minimum: int = 1) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}")
    return value


def _parse_float(raw: str | None, default: float, name: str, *, minimum: float = 0.1) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}")
    return value


@dataclass(frozen=True)
class OpenSearchConfig:
    """Connection and index settings for OpenSearch."""

    url: str = DEFAULT_OPENSEARCH_URL
    username: str = DEFAULT_OPENSEARCH_USERNAME
    password: str = field(default="", repr=False)
    verify_ssl: bool = False
    ca_certs: str | None = None
    index_name: str = DEFAULT_OPENSEARCH_INDEX
    number_of_shards: int = 1
    number_of_replicas: int = 0
    timeout: float = 30.0

    def __post_init__(self) -> None:
        if not self.url or not self.url.startswith(("http://", "https://")):
            raise ConfigError("OPENSEARCH_URL must start with http:// or https://")
        if not self.index_name.strip():
            raise ConfigError("OPENSEARCH_INDEX_NAME must not be empty")
        if self.url.startswith("https://") and not self.password:
            raise ConfigError("OPENSEARCH_PASSWORD is required when connecting to OpenSearch over HTTPS")

    @classmethod
    def from_env(
        cls,
        *,
        url: str | None = None,
        index_name: str | None = None,
    ) -> OpenSearchConfig:
        resolved_url = (url or os.getenv("OPENSEARCH_URL") or DEFAULT_OPENSEARCH_URL).strip()
        resolved_user = (os.getenv("OPENSEARCH_USERNAME") or DEFAULT_OPENSEARCH_USERNAME).strip()
        resolved_password = os.getenv("OPENSEARCH_PASSWORD") or ""
        verify_ssl = _parse_bool(os.getenv("OPENSEARCH_VERIFY_SSL"), False, "OPENSEARCH_VERIFY_SSL")
        ca_certs = (os.getenv("OPENSEARCH_CA_CERTS") or "").strip() or None
        resolved_index = (index_name or os.getenv("OPENSEARCH_INDEX_NAME") or DEFAULT_OPENSEARCH_INDEX).strip()
        shards = _parse_int(os.getenv("OPENSEARCH_NUMBER_OF_SHARDS"), 1, "OPENSEARCH_NUMBER_OF_SHARDS", minimum=1)
        replicas = _parse_int(os.getenv("OPENSEARCH_NUMBER_OF_REPLICAS"), 0, "OPENSEARCH_NUMBER_OF_REPLICAS", minimum=0)
        timeout = _parse_float(os.getenv("OPENSEARCH_TIMEOUT"), 30.0, "OPENSEARCH_TIMEOUT")
        return cls(
            url=resolved_url,
            username=resolved_user,
            password=resolved_password,
            verify_ssl=verify_ssl,
            ca_certs=ca_certs,
            index_name=resolved_index,
            number_of_shards=shards,
            number_of_replicas=replicas,
            timeout=timeout,
        )


@dataclass(frozen=True)
class EmbeddingConfig:
    """Connection and batching settings for an OpenAI-compatible embedding endpoint."""

    base_url: str
    api_key: str = field(default="", repr=False)
    model: str = DEFAULT_EMBEDDING_MODEL
    dimension: int | None = DEFAULT_EMBEDDING_DIM
    batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE
    timeout: float = DEFAULT_EMBEDDING_TIMEOUT

    def __post_init__(self) -> None:
        if not self.base_url or not self.base_url.startswith(("http://", "https://")):
            raise ConfigError("RAG_EMBEDDING_BASE_URL must be set and start with http:// or https://")
        if not self.model.strip():
            raise ConfigError("RAG_EMBEDDING_MODEL must not be empty")
        if self.dimension is not None and self.dimension <= 0:
            raise ConfigError("RAG_EMBEDDING_DIM must be a positive integer")
        if not 1 <= self.batch_size <= MAX_EMBEDDING_BATCH_SIZE:
            raise ConfigError(
                f"RAG_EMBEDDING_BATCH_SIZE must be between 1 and {MAX_EMBEDDING_BATCH_SIZE}, got {self.batch_size}"
            )
        if self.timeout <= 0:
            raise ConfigError("RAG_EMBEDDING_TIMEOUT must be positive")

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        model: str | None = None,
        batch_size: int | None = None,
    ) -> EmbeddingConfig:
        resolved_url = (base_url or os.getenv("RAG_EMBEDDING_BASE_URL") or "").strip()
        resolved_key = (os.getenv("RAG_EMBEDDING_API_KEY") or "").strip()
        resolved_model = (model or os.getenv("RAG_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL).strip()
        raw_dim = os.getenv("RAG_EMBEDDING_DIM")
        dimension = (
            _parse_int(raw_dim, DEFAULT_EMBEDDING_DIM, "RAG_EMBEDDING_DIM", minimum=1)
            if raw_dim is None or raw_dim.strip() != ""
            else None
        )
        resolved_batch = (
            batch_size
            if batch_size is not None
            else _parse_int(os.getenv("RAG_EMBEDDING_BATCH_SIZE"), DEFAULT_EMBEDDING_BATCH_SIZE, "RAG_EMBEDDING_BATCH_SIZE", minimum=1)
        )
        timeout = _parse_float(os.getenv("RAG_EMBEDDING_TIMEOUT"), DEFAULT_EMBEDDING_TIMEOUT, "RAG_EMBEDDING_TIMEOUT")
        return cls(
            base_url=resolved_url,
            api_key=resolved_key,
            model=resolved_model,
            dimension=dimension,
            batch_size=resolved_batch,
            timeout=timeout,
        )


@dataclass(frozen=True)
class LLMConfig:
    """Connection and generation settings for an OpenAI-compatible chat endpoint."""

    base_url: str
    api_key: str = field(default="", repr=False)
    model: str = ""
    timeout: float = DEFAULT_LLM_TIMEOUT
    temperature: float = DEFAULT_LLM_TEMPERATURE
    max_tokens: int = DEFAULT_LLM_MAX_TOKENS

    def __post_init__(self) -> None:
        if not self.base_url or not self.base_url.startswith(("http://", "https://")):
            raise ConfigError(
                "RAG_LLM_BASE_URL (or RAG_EMBEDDING_BASE_URL) must be set and start with http:// or https://"
            )
        if not self.model.strip():
            raise ConfigError("RAG_LLM_MODEL must be set and non-empty")
        if self.timeout <= 0:
            raise ConfigError("RAG_LLM_TIMEOUT must be positive")
        if not 0.0 <= self.temperature <= 2.0:
            raise ConfigError(f"RAG_LLM_TEMPERATURE must be between 0.0 and 2.0, got {self.temperature}")
        if self.max_tokens < 1:
            raise ConfigError(f"RAG_LLM_MAX_TOKENS must be >= 1, got {self.max_tokens}")

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMConfig:
        explicit_llm_url = (base_url or os.getenv("RAG_LLM_BASE_URL") or "").strip()
        fallback_emb_url = (os.getenv("RAG_EMBEDDING_BASE_URL") or "").strip()
        resolved_url = explicit_llm_url or fallback_emb_url

        explicit_llm_key = (os.getenv("RAG_LLM_API_KEY") or "").strip()
        # Only fall back to RAG_EMBEDDING_API_KEY when reusing the embedding proxy URL.
        if explicit_llm_key:
            resolved_key = explicit_llm_key
        elif not explicit_llm_url and fallback_emb_url:
            resolved_key = (os.getenv("RAG_EMBEDDING_API_KEY") or "").strip()
        else:
            resolved_key = ""

        resolved_model = (model or os.getenv("RAG_LLM_MODEL") or "").strip()
        timeout = _parse_float(os.getenv("RAG_LLM_TIMEOUT"), DEFAULT_LLM_TIMEOUT, "RAG_LLM_TIMEOUT")
        resolved_temp = (
            temperature
            if temperature is not None
            else _parse_float(
                os.getenv("RAG_LLM_TEMPERATURE"),
                DEFAULT_LLM_TEMPERATURE,
                "RAG_LLM_TEMPERATURE",
                minimum=0.0,
            )
        )
        resolved_max_tokens = (
            max_tokens
            if max_tokens is not None
            else _parse_int(os.getenv("RAG_LLM_MAX_TOKENS"), DEFAULT_LLM_MAX_TOKENS, "RAG_LLM_MAX_TOKENS", minimum=1)
        )
        return cls(
            base_url=resolved_url,
            api_key=resolved_key,
            model=resolved_model,
            timeout=timeout,
            temperature=resolved_temp,
            max_tokens=resolved_max_tokens,
        )


def _parse_languages(raw: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if raw is None or not raw.strip():
        return default
    parts = [item.strip() for item in raw.split(",") if item.strip()]
    if not parts:
        return default
    return tuple(dict.fromkeys(parts))


@dataclass(frozen=True)
class DoclingConfig:
    """Connection and conversion settings for ``docling-serve``."""

    url: str = DEFAULT_DOCLING_URL
    timeout: float = DEFAULT_DOCLING_TIMEOUT
    ocr: bool = False
    ocr_languages: tuple[str, ...] = DEFAULT_DOCLING_OCR_LANGUAGES
    table_structure: bool = True
    include_images: bool = False

    def __post_init__(self) -> None:
        if not self.url or not self.url.startswith(("http://", "https://")):
            raise ConfigError("RAG_DOCLING_URL must start with http:// or https://")
        if self.timeout <= 0:
            raise ConfigError("RAG_DOCLING_TIMEOUT must be positive")
        if not self.ocr_languages:
            raise ConfigError("RAG_DOCLING_OCR_LANGUAGES must contain at least one language")

    @property
    def parser_key(self) -> str:
        """Deterministic parser signature used to detect extraction setting changes."""
        langs = "+".join(self.ocr_languages) if self.ocr else "-"
        return f"docling:ocr={int(self.ocr)},lang={langs},table={int(self.table_structure)}"

    @classmethod
    def from_env(
        cls,
        *,
        url: str | None = None,
        ocr: bool | None = None,
        ocr_languages: str | None = None,
        table_structure: bool | None = None,
        include_images: bool | None = None,
    ) -> DoclingConfig:
        resolved_url = (url or os.getenv("RAG_DOCLING_URL") or DEFAULT_DOCLING_URL).strip()
        timeout = _parse_float(os.getenv("RAG_DOCLING_TIMEOUT"), DEFAULT_DOCLING_TIMEOUT, "RAG_DOCLING_TIMEOUT")
        resolved_ocr = (
            ocr if ocr is not None else _parse_bool(os.getenv("RAG_DOCLING_OCR"), False, "RAG_DOCLING_OCR")
        )
        resolved_langs = _parse_languages(
            ocr_languages if ocr_languages is not None else os.getenv("RAG_DOCLING_OCR_LANGUAGES"),
            DEFAULT_DOCLING_OCR_LANGUAGES,
        )
        resolved_table = (
            table_structure
            if table_structure is not None
            else _parse_bool(os.getenv("RAG_DOCLING_TABLE_STRUCTURE"), True, "RAG_DOCLING_TABLE_STRUCTURE")
        )
        resolved_images = (
            include_images
            if include_images is not None
            else _parse_bool(os.getenv("RAG_DOCLING_INCLUDE_IMAGES"), False, "RAG_DOCLING_INCLUDE_IMAGES")
        )
        return cls(
            url=resolved_url,
            timeout=timeout,
            ocr=resolved_ocr,
            ocr_languages=resolved_langs,
            table_structure=resolved_table,
            include_images=resolved_images,
        )


@dataclass(frozen=True)
class JudgeConfig:
    """Optional LLM-as-judge endpoint settings (falls back to ``LLMConfig``)."""

    base_url: str
    api_key: str = field(default="", repr=False)
    model: str = ""
    timeout: float = DEFAULT_LLM_TIMEOUT
    max_tokens: int = 512

    def to_llm_config(self) -> LLMConfig:
        return LLMConfig(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            timeout=self.timeout,
            temperature=0.0,
            max_tokens=self.max_tokens,
        )

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        model: str | None = None,
    ) -> JudgeConfig:
        explicit_url = (base_url or os.getenv("RAG_JUDGE_BASE_URL") or "").strip()
        fallback_llm = (os.getenv("RAG_LLM_BASE_URL") or os.getenv("RAG_EMBEDDING_BASE_URL") or "").strip()
        resolved_url = explicit_url or fallback_llm

        explicit_key = (os.getenv("RAG_JUDGE_API_KEY") or "").strip()
        if explicit_key:
            resolved_key = explicit_key
        elif not explicit_url:
            resolved_key = (os.getenv("RAG_LLM_API_KEY") or os.getenv("RAG_EMBEDDING_API_KEY") or "").strip()
        else:
            resolved_key = ""

        resolved_model = (model or os.getenv("RAG_JUDGE_MODEL") or os.getenv("RAG_LLM_MODEL") or "").strip()
        timeout = _parse_float(os.getenv("RAG_JUDGE_TIMEOUT"), DEFAULT_LLM_TIMEOUT, "RAG_JUDGE_TIMEOUT")
        max_tokens = _parse_int(os.getenv("RAG_JUDGE_MAX_TOKENS"), 512, "RAG_JUDGE_MAX_TOKENS", minimum=1)
        cfg = cls(
            base_url=resolved_url,
            api_key=resolved_key,
            model=resolved_model,
            timeout=timeout,
            max_tokens=max_tokens,
        )
        cfg.to_llm_config()
        return cfg


@dataclass(frozen=True)
class ServerConfig:
    """HTTP server settings for ``rag serve``."""

    host: str = DEFAULT_API_HOST
    port: int = DEFAULT_API_PORT
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    upload_dir: Path = DEFAULT_UPLOAD_DIR

    def __post_init__(self) -> None:
        if not self.host.strip():
            raise ConfigError("RAG_API_HOST must not be empty")
        if not 1 <= self.port <= 65535:
            raise ConfigError(f"RAG_API_PORT must be between 1 and 65535, got {self.port}")

    @classmethod
    def from_env(
        cls,
        *,
        host: str | None = None,
        port: int | None = None,
        cors_origins: str | None = None,
        upload_dir: Path | None = None,
    ) -> ServerConfig:
        resolved_host = (host or os.getenv("RAG_API_HOST") or DEFAULT_API_HOST).strip()
        resolved_port = (
            port
            if port is not None
            else _parse_int(os.getenv("RAG_API_PORT"), DEFAULT_API_PORT, "RAG_API_PORT", minimum=1)
        )
        raw_origins = cors_origins if cors_origins is not None else os.getenv("RAG_CORS_ORIGINS")
        if raw_origins is not None and raw_origins.strip():
            resolved_origins = tuple(
                dict.fromkeys(item.strip() for item in raw_origins.split(",") if item.strip())
            )
        else:
            resolved_origins = DEFAULT_CORS_ORIGINS
        raw_upload = str(upload_dir) if upload_dir is not None else (os.getenv("RAG_UPLOAD_DIR") or "").strip()
        resolved_upload = Path(raw_upload) if raw_upload else DEFAULT_UPLOAD_DIR
        return cls(
            host=resolved_host,
            port=resolved_port,
            cors_origins=resolved_origins,
            upload_dir=resolved_upload,
        )


@dataclass(frozen=True)
class GoogleDriveConfig:
    """Google OAuth 2.0 and Google Drive v3 API settings."""

    client_id: str = ""
    client_secret: str = field(default="", repr=False)
    redirect_uri: str = DEFAULT_GOOGLE_OAUTH_REDIRECT_URI
    frontend_redirect_url: str = DEFAULT_GOOGLE_OAUTH_FRONTEND_REDIRECT
    token_path: Path = DEFAULT_GOOGLE_OAUTH_TOKEN_PATH
    timeout: float = DEFAULT_GOOGLE_DRIVE_TIMEOUT

    def __post_init__(self) -> None:
        if not self.redirect_uri or not self.redirect_uri.startswith(("http://", "https://")):
            raise ConfigError("GOOGLE_OAUTH_REDIRECT_URI must start with http:// or https://")
        if not self.frontend_redirect_url or not self.frontend_redirect_url.startswith(("http://", "https://")):
            raise ConfigError("GOOGLE_OAUTH_FRONTEND_REDIRECT must start with http:// or https://")
        if self.timeout <= 0:
            raise ConfigError("GOOGLE_DRIVE_TIMEOUT must be positive")

    @property
    def is_configured(self) -> bool:
        """Return True when both OAuth client ID and client secret are present."""
        return bool(self.client_id.strip() and self.client_secret.strip())

    def require_configured(self) -> None:
        """Raise ``ConfigError`` if OAuth client credentials are missing."""
        if not self.client_id.strip():
            raise ConfigError("GOOGLE_OAUTH_CLIENT_ID must be set to use Google Drive OAuth")
        if not self.client_secret.strip():
            raise ConfigError("GOOGLE_OAUTH_CLIENT_SECRET must be set to use Google Drive OAuth")

    @classmethod
    def from_env(
        cls,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
        frontend_redirect_url: str | None = None,
        token_path: Path | None = None,
        timeout: float | None = None,
    ) -> GoogleDriveConfig:
        resolved_id = (client_id if client_id is not None else (os.getenv("GOOGLE_OAUTH_CLIENT_ID") or "")).strip()
        resolved_secret = (
            client_secret if client_secret is not None else (os.getenv("GOOGLE_OAUTH_CLIENT_SECRET") or "")
        ).strip()
        resolved_redirect = (
            redirect_uri
            if redirect_uri is not None
            else (os.getenv("GOOGLE_OAUTH_REDIRECT_URI") or DEFAULT_GOOGLE_OAUTH_REDIRECT_URI)
        ).strip()
        resolved_frontend = (
            frontend_redirect_url
            if frontend_redirect_url is not None
            else (os.getenv("GOOGLE_OAUTH_FRONTEND_REDIRECT") or DEFAULT_GOOGLE_OAUTH_FRONTEND_REDIRECT)
        ).strip()
        raw_token_path = (
            str(token_path)
            if token_path is not None
            else (os.getenv("GOOGLE_OAUTH_TOKEN_PATH") or "").strip()
        )
        resolved_token_path = Path(raw_token_path) if raw_token_path else DEFAULT_GOOGLE_OAUTH_TOKEN_PATH
        resolved_timeout = (
            timeout
            if timeout is not None
            else _parse_float(os.getenv("GOOGLE_DRIVE_TIMEOUT"), DEFAULT_GOOGLE_DRIVE_TIMEOUT, "GOOGLE_DRIVE_TIMEOUT")
        )
        return cls(
            client_id=resolved_id,
            client_secret=resolved_secret,
            redirect_uri=resolved_redirect,
            frontend_redirect_url=resolved_frontend,
            token_path=resolved_token_path,
            timeout=resolved_timeout,
        )
