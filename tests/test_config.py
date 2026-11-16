from __future__ import annotations

import pytest

from rag.config import ConfigError, LLMConfig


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
