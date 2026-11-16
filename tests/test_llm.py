from __future__ import annotations

import json

import httpx
import pytest

from rag.config import LLMConfig
from rag.llm import ChatMessage, LLMError, OpenAICompatibleLLM


def test_llm_client_sends_expected_request_and_returns_content():
    captured: list[tuple[dict[str, str], dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((dict(request.headers), json.loads(request.content.decode("utf-8"))))
        return httpx.Response(
            200,
            json={"choices": [{"index": 0, "message": {"role": "assistant", "content": '{"status":"answered"}'}}]},
        )

    cfg = LLMConfig(
        base_url="https://llm.ngrok.app/v1/",
        api_key="sk-llm-secret-1234",
        model="qwen2.5:7b-instruct",
        temperature=0.1,
        max_tokens=256,
    )
    llm = OpenAICompatibleLLM(cfg, client=httpx.Client(transport=httpx.MockTransport(handler)))

    reply = llm.complete(
        [
            ChatMessage(role="system", content="sys"),
            ChatMessage(role="user", content="hello"),
        ]
    )

    assert reply == '{"status":"answered"}'
    assert len(captured) == 1
    headers, payload = captured[0]
    assert headers["authorization"] == "Bearer sk-llm-secret-1234"
    assert headers["ngrok-skip-browser-warning"] == "true"
    assert payload == {
        "model": "qwen2.5:7b-instruct",
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hello"},
        ],
        "temperature": 0.1,
        "max_tokens": 256,
    }


def test_llm_http_error_and_timeout_do_not_leak_api_key():
    secret = "sk-llm-super-secret-token-8888"

    def http_500(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "server error"})

    cfg = LLMConfig(base_url="https://llm.ngrok.app/v1", api_key=secret, model="qwen2.5:7b")
    llm_500 = OpenAICompatibleLLM(cfg, client=httpx.Client(transport=httpx.MockTransport(http_500)))
    with pytest.raises(LLMError, match="HTTP 500") as exc_http:
        llm_500.complete([ChatMessage(role="user", content="hi")])
    assert secret not in str(exc_http.value)

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    llm_timeout = OpenAICompatibleLLM(cfg, client=httpx.Client(transport=httpx.MockTransport(timeout_handler)))
    with pytest.raises(LLMError, match="ReadTimeout") as exc_timeout:
        llm_timeout.complete([ChatMessage(role="user", content="hi")])
    assert secret not in str(exc_timeout.value)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not-json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
    ],
)
def test_llm_rejects_malformed_json_or_empty_choices(response: httpx.Response):
    cfg = LLMConfig(base_url="https://llm.ngrok.app/v1", api_key="", model="qwen2.5:7b")
    llm = OpenAICompatibleLLM(cfg, client=httpx.Client(transport=httpx.MockTransport(lambda _r: response)))

    with pytest.raises(LLMError):
        llm.complete([ChatMessage(role="user", content="hi")])
