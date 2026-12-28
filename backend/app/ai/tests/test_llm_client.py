"""大模型客户端单元测试：用 httpx.MockTransport，不产生真实网络请求。"""

from __future__ import annotations

import json

import httpx
import pytest

from app.ai.config import Settings
from app.ai.exceptions import LLMConfigError, LLMError
from app.ai.llm_client import LLMClient


def make_client(handler, **overrides):
    settings = Settings(
        **{
            "llm_api_key": "sk-test",
            "llm_api_base": "https://api.example.com/v1",
            "llm_model": "test-model",
            "llm_timeout": 5.0,
            "llm_max_retries": 2,
            **overrides,
        }
    )
    return LLMClient(settings, transport=httpx.MockTransport(handler), sleep=lambda _seconds: None)


def ok_response(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_generate_sends_openai_compatible_request():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return ok_response('{"cards": []}')

    client = make_client(handler)
    try:
        assert client.generate("你好", system="你是出题助手") == '{"cards": []}'
    finally:
        client.close()

    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://api.example.com/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    body = json.loads(request.content)
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "你是出题助手"},
        {"role": "user", "content": "你好"},
    ]
    assert body["stream"] is False
    assert body["response_format"] == {"type": "json_object"}


def test_missing_api_key_raises_config_error_without_request():
    def handler(request):
        raise AssertionError("不应发出请求")

    client = make_client(handler, llm_api_key="  ")
    try:
        with pytest.raises(LLMConfigError) as excinfo:
            client.generate("你好")
        assert "AI_LLM_API_KEY" in str(excinfo.value)
    finally:
        client.close()


def test_auth_failure_is_not_retried():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    client = make_client(handler)
    try:
        with pytest.raises(LLMError) as excinfo:
            client.generate("你好")
        assert "鉴权失败" in str(excinfo.value)
        assert calls == 1
    finally:
        client.close()


def test_rate_limit_is_retried_then_succeeds():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        return ok_response("恢复成功")

    client = make_client(handler)
    try:
        assert client.generate("你好") == "恢复成功"
        assert calls == 2
    finally:
        client.close()


def test_server_error_exhausts_retries():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": {"message": "unavailable"}})

    client = make_client(handler)
    try:
        with pytest.raises(LLMError):
            client.generate("你好")
        assert calls == 3  # 首次 + 重试 2 次
    finally:
        client.close()


def test_other_4xx_is_not_retried_and_keeps_detail():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(400, json={"error": {"message": "bad prompt"}})

    client = make_client(handler)
    try:
        with pytest.raises(LLMError) as excinfo:
            client.generate("你好")
        assert "bad prompt" in str(excinfo.value)
        assert calls == 1
    finally:
        client.close()


def test_network_error_exhausts_retries():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("boom", request=request)

    client = make_client(handler)
    try:
        with pytest.raises(LLMError):
            client.generate("你好")
        assert calls == 3
    finally:
        client.close()


def test_empty_content_is_an_error():
    client = make_client(lambda request: httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}))
    try:
        with pytest.raises(LLMError):
            client.generate("你好")
    finally:
        client.close()
