from __future__ import annotations

import pytest

from rag.config import ConfigError, DoclingConfig, GoogleDriveConfig, LLMConfig, ServerConfig


def test_llm_config_explicit_env_and_secret_redaction(monkeypatch):
    secret = "sk-llm-super-secret-9999"
    monkeypatch.setenv("RAG_LLM_BASE_URL", "https://llm.ngrok.app/v1")
    monkeypatch.setenv("RAG_LLM_API_KEY", secret)
    monkeypatch.setenv("RAG_LLM_MODEL", "qwen2.5:7b-instruct")
    monkeypatch.setenv("RAG_LLM_TIMEOUT", "45")
    monkeypatch.setenv("RAG_LLM_TEMPERATURE", "0.2")
    monkeypatch.setenv("RAG_LLM_MAX_TOKENS", "512")

    cfg = LLMConfig.from_env()
    assert cfg.base_url == "https://llm.ngrok.app/v1"
    assert cfg.api_key == secret
    assert cfg.model == "qwen2.5:7b-instruct"
    assert cfg.timeout == 45.0
    assert cfg.temperature == 0.2
    assert cfg.max_tokens == 512
    assert secret not in repr(cfg)


def test_llm_config_falls_back_to_embedding_proxy_when_unset(monkeypatch):
    emb_secret = "sk-emb-shared-secret"
    monkeypatch.delenv("RAG_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("RAG_LLM_API_KEY", raising=False)
    monkeypatch.setenv("RAG_EMBEDDING_BASE_URL", "https://shared.ngrok.app/v1")
    monkeypatch.setenv("RAG_EMBEDDING_API_KEY", emb_secret)
    monkeypatch.setenv("RAG_LLM_MODEL", "qwen2.5:7b-instruct")

    cfg = LLMConfig.from_env()
    assert cfg.base_url == "https://shared.ngrok.app/v1"
    assert cfg.api_key == emb_secret


def test_llm_config_does_not_leak_embedding_key_to_separate_llm_url(monkeypatch):
    monkeypatch.setenv("RAG_LLM_BASE_URL", "https://separate-llm.ngrok.app/v1")
    monkeypatch.delenv("RAG_LLM_API_KEY", raising=False)
    monkeypatch.setenv("RAG_EMBEDDING_BASE_URL", "https://emb.ngrok.app/v1")
    monkeypatch.setenv("RAG_EMBEDDING_API_KEY", "sk-emb-only")
    monkeypatch.setenv("RAG_LLM_MODEL", "qwen2.5:7b-instruct")

    cfg = LLMConfig.from_env()
    assert cfg.base_url == "https://separate-llm.ngrok.app/v1"
    assert cfg.api_key == ""


def test_llm_config_validation_errors(monkeypatch):
    monkeypatch.delenv("RAG_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("RAG_EMBEDDING_BASE_URL", raising=False)
    monkeypatch.setenv("RAG_LLM_MODEL", "qwen2.5:7b-instruct")

    with pytest.raises(ConfigError, match="RAG_LLM_BASE_URL"):
        LLMConfig.from_env()

    with pytest.raises(ConfigError, match="RAG_LLM_MODEL"):
        LLMConfig(base_url="https://example.com/v1", model="   ")

    with pytest.raises(ConfigError, match="RAG_LLM_TEMPERATURE"):
        LLMConfig(base_url="https://example.com/v1", model="m", temperature=2.5)

    with pytest.raises(ConfigError, match="RAG_LLM_MAX_TOKENS"):
        LLMConfig(base_url="https://example.com/v1", model="m", max_tokens=0)


def test_docling_config_defaults_overrides_and_parser_key(monkeypatch):
    for var in (
        "RAG_DOCLING_URL",
        "RAG_DOCLING_TIMEOUT",
        "RAG_DOCLING_OCR",
        "RAG_DOCLING_OCR_LANGUAGES",
        "RAG_DOCLING_TABLE_STRUCTURE",
        "RAG_DOCLING_INCLUDE_IMAGES",
    ):
        monkeypatch.delenv(var, raising=False)

    default_cfg = DoclingConfig.from_env()
    assert default_cfg.url == "http://127.0.0.1:5001"
    assert default_cfg.timeout == 300.0
    assert default_cfg.ocr is False
    assert default_cfg.ocr_languages == ("vi", "en")
    assert default_cfg.table_structure is True
    assert default_cfg.include_images is False
    assert default_cfg.parser_key == "docling:ocr=0,lang=-,table=1"

    monkeypatch.setenv("RAG_DOCLING_URL", "http://docling.local:5001")
    monkeypatch.setenv("RAG_DOCLING_OCR", "true")
    monkeypatch.setenv("RAG_DOCLING_OCR_LANGUAGES", "en, vi, en")
    monkeypatch.setenv("RAG_DOCLING_TABLE_STRUCTURE", "false")
    monkeypatch.setenv("RAG_DOCLING_INCLUDE_IMAGES", "true")
    custom_cfg = DoclingConfig.from_env()
    assert custom_cfg.url == "http://docling.local:5001"
    assert custom_cfg.ocr is True
    assert custom_cfg.ocr_languages == ("en", "vi")
    assert custom_cfg.table_structure is False
    assert custom_cfg.include_images is True
    assert custom_cfg.parser_key == "docling:ocr=1,lang=en+vi,table=0"

    with pytest.raises(ConfigError, match="RAG_DOCLING_URL"):
        DoclingConfig(url="ftp://invalid")


def test_server_config_defaults_and_overrides(monkeypatch, tmp_path):
    for var in ("RAG_API_HOST", "RAG_API_PORT", "RAG_CORS_ORIGINS", "RAG_UPLOAD_DIR"):
        monkeypatch.delenv(var, raising=False)

    default_cfg = ServerConfig.from_env()
    assert default_cfg.host == "127.0.0.1"
    assert default_cfg.port == 8000
    assert default_cfg.cors_origins == ("http://localhost:3000", "http://127.0.0.1:3000")

    monkeypatch.setenv("RAG_API_HOST", "0.0.0.0")
    monkeypatch.setenv("RAG_API_PORT", "9000")
    monkeypatch.setenv("RAG_CORS_ORIGINS", "https://app.example.com, http://localhost:3000")
    monkeypatch.setenv("RAG_UPLOAD_DIR", str(tmp_path / "uploads"))
    custom = ServerConfig.from_env()
    assert custom.host == "0.0.0.0"
    assert custom.port == 9000
    assert custom.cors_origins == ("https://app.example.com", "http://localhost:3000")
    assert custom.upload_dir == tmp_path / "uploads"

    with pytest.raises(ConfigError, match="RAG_API_PORT"):
        ServerConfig(port=70000)


def test_google_drive_config_defaults_env_and_secret_redaction(monkeypatch, tmp_path):
    for var in (
        "GOOGLE_OAUTH_CLIENT_ID",
        "GOOGLE_OAUTH_CLIENT_SECRET",
        "GOOGLE_OAUTH_REDIRECT_URI",
        "GOOGLE_OAUTH_FRONTEND_REDIRECT",
        "GOOGLE_OAUTH_TOKEN_PATH",
        "GOOGLE_DRIVE_TIMEOUT",
    ):
        monkeypatch.delenv(var, raising=False)

    unconfigured = GoogleDriveConfig.from_env()
    assert unconfigured.is_configured is False
    with pytest.raises(ConfigError, match="GOOGLE_OAUTH_CLIENT_ID"):
        unconfigured.require_configured()

    secret = "GOCSPX-super-secret-value"
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "client-id-123.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", secret)
    monkeypatch.setenv("GOOGLE_OAUTH_REDIRECT_URI", "https://rag.example.com/api/v1/connectors/gdrive/auth/callback")
    monkeypatch.setenv("GOOGLE_OAUTH_FRONTEND_REDIRECT", "https://rag.example.com/knowledge")
    monkeypatch.setenv("GOOGLE_OAUTH_TOKEN_PATH", str(tmp_path / "gdrive_token.json"))
    monkeypatch.setenv("GOOGLE_DRIVE_TIMEOUT", "45")

    configured = GoogleDriveConfig.from_env()
    assert configured.is_configured is True
    configured.require_configured()
    assert configured.token_path == tmp_path / "gdrive_token.json"
    assert configured.timeout == 45.0
    assert secret not in repr(configured)

    with pytest.raises(ConfigError, match="GOOGLE_OAUTH_REDIRECT_URI"):
        GoogleDriveConfig(redirect_uri="ftp://invalid")

