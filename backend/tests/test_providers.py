"""Test 3 provider thật với máy chủ giả (httpx.MockTransport): dựng request đúng,
đọc đúng luồng SSE của từng hãng, phân loại lỗi -> thông báo tiếng Việt, không lộ key."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.providers.anthropic import AnthropicProvider
from app.providers.base import ChatMessage, StreamEvent
from app.providers.errors import MESSAGES, redact
from app.providers.gemini import GeminiProvider
from app.providers.openai import OpenAIProvider
from app.providers.model_info import ModelInfo
from app.providers.registry import ModelError, ModelRegistry, build_providers

KEYS = {
    "anthropic": "sk-ant-api03-SECRETSECRETSECRET",
    "openai": "sk-proj-SECRETSECRETSECRET123",
    "gemini": "AIzaSyFAKEFAKEFAKEFAKEFAKEFAKE12",
}
MSGS = [ChatMessage("user", "Xin chào"), ChatMessage("assistant", "Chào bạn"), ChatMessage("user", "Hỏi tiếp")]


def sse_body(events: list[tuple[str | None, dict | str]]) -> bytes:
    out = []
    for name, data in events:
        if name:
            out.append(f"event: {name}")
        out.append("data: " + (data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)))
        out.append("")
    return ("\n".join(out) + "\n").encode()


def make(cls, handler, key=None):
    p = cls(KEYS[cls.id] if key is None else key, timeout=5)
    p.transport = httpx.MockTransport(handler)
    return p


def info(provider_id, model="m-1", *, reasoning=False, levels=(), options=None, reasoning_map=None,
         max_output_tokens=None):
    """ModelInfo cho test. Mặc định: model không suy luận (không gửi tham số suy luận)."""
    return ModelInfo(
        id=f"{provider_id}:{model}", provider=provider_id, model=model, label=model,
        max_output_tokens=max_output_tokens, supports_reasoning=reasoning,
        reasoning_levels=tuple(levels), default_reasoning=levels[0] if levels else None,
        reasoning_map=reasoning_map or {}, options=options or {},
    )


def collect(provider, model="m-1", level="high", **kw) -> list[StreamEvent]:
    m = model if isinstance(model, ModelInfo) else info(provider.id, model,
                                                         max_output_tokens=kw.pop("max_output_tokens", None),
                                                         options=kw.pop("options", None))
    async def run():
        return [e async for e in provider.stream_chat(MSGS, "Hệ thống", m, level, **kw)]
    return asyncio.run(run())


def text_of(events):
    return "".join(e.text for e in events if e.type == "token")


def only_error(events) -> StreamEvent:
    errors = [e for e in events if e.type == "error"]
    assert len(errors) == 1 and events[-1].type == "error", events
    return errors[0]


def assert_no_secret(provider, err):
    secret = provider.api_key
    assert secret not in err.text
    assert secret not in err.error.detail


# ================================================================== Anthropic

ANTHROPIC_OK = [
    ("message_start", {"type": "message_start", "message": {"id": "msg_1", "usage": {
        "input_tokens": 100, "cache_read_input_tokens": 20, "cache_creation_input_tokens": 5, "output_tokens": 1}}}),
    ("ping", {"type": "ping"}),
    ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Đang nghĩ"}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "abc"}}),
    ("content_block_start", {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Năm 938 "}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "[1]."}}),
    ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 42}}),
    ("message_stop", {"type": "message_stop"}),
]


def test_anthropic_stream_and_request():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=sse_body(ANTHROPIC_OK), headers={"content-type": "text/event-stream"})

    p = make(AnthropicProvider, handler)
    events = collect(p, model="claude-opus-5-5", max_output_tokens=1234, options={"fallbacks": "default"})

    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == KEYS["anthropic"]
    assert seen["headers"]["anthropic-version"] == "2026-10-21"
    assert seen["headers"]["anthropic-beta"] == "server-side-fallback-2026-07-01"
    body = seen["body"]
    assert body["model"] == "claude-opus-5-5" and body["stream"] is True
    assert body["max_tokens"] == 1234
    # System prompt gửi dạng block có cache_control (prompt caching).
    assert body["system"] == [{"type": "text", "text": "Hệ thống", "cache_control": {"type": "ephemeral"}}]
    assert body["fallbacks"] == "default"
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    # API version 2026-10-21 từ chối temperature/top_p/top_k; model không suy luận -> không gửi thinking.
    for banned in ("temperature", "top_p", "top_k", "thinking", "output_config"):
        assert banned not in body

    assert [e.type for e in events] == ["thinking", "token", "token", "usage"]
    assert text_of(events) == "Năm 938 [1]."
    u = events[-1].usage
    assert (u.input_tokens, u.output_tokens, u.cached_input_tokens) == (125, 42, 20)
    assert events[-1].finish_reason == "stop"


def test_anthropic_no_fallback_header_without_option():
    seen = {}

    def handler(request):
        seen["h"] = request.headers
        seen["b"] = json.loads(request.content)
        return httpx.Response(200, content=sse_body(ANTHROPIC_OK))

    collect(make(AnthropicProvider, handler))
    assert "anthropic-beta" not in seen["h"] and "fallbacks" not in seen["b"]


@pytest.mark.parametrize(
    "status, error_type, message, code",
    [
        (401, "authentication_error", "invalid x-api-key", "auth"),
        (403, "permission_error", "no access", "permission"),
        (404, "not_found_error", "model: claude-x", "model_not_found"),
        (400, "invalid_request_error", "Your credit balance is too low", "quota"),
        (400, "invalid_request_error", "prompt is too long: 2000000 tokens > 1000000", "context_too_long"),
        (400, "invalid_request_error", "temperature: Extra inputs", "bad_request"),
        (402, "billing_error", "payment", "quota"),
        (429, "rate_limit_error", "spend limit reached", "quota"),
    ],
)
def test_anthropic_http_errors(status, error_type, message, code):
    calls = []

    def handler(request):
        calls.append(1)
        body = {"type": "error", "error": {"type": error_type, "message": message + " " + KEYS["anthropic"]}}
        return httpx.Response(status, json=body)

    p = make(AnthropicProvider, handler)
    err = only_error(collect(p))
    assert err.error.code == code
    assert err.text == MESSAGES[code].replace("{provider}", p.label).replace("{key_env}", p.key_env).replace("{model}", "m-1")
    assert_no_secret(p, err)
    assert len(calls) == 1  # lỗi không tạm thời: không thử lại


def test_anthropic_overloaded_is_retried_then_succeeds(monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(529, json={"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})
        return httpx.Response(200, content=sse_body(ANTHROPIC_OK))

    events = collect(make(AnthropicProvider, handler))
    assert len(calls) == 3
    assert text_of(events) == "Năm 938 [1]."


def test_anthropic_overloaded_gives_up(monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(529, json={"type": "error", "error": {"type": "overloaded_error", "message": "x"}})

    err = only_error(collect(make(AnthropicProvider, handler)))
    assert err.error.code == "overloaded" and len(calls) == 3
    assert "quá tải" in err.text


def test_anthropic_rate_limit_long_wait_not_retried(monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "60"},
                              json={"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}})

    err = only_error(collect(make(AnthropicProvider, handler)))
    assert err.error.code == "rate_limit" and len(calls) == 1
    assert "đợi" in err.text


def test_anthropic_mid_stream_error_and_refusal():
    def overloaded(request):
        return httpx.Response(200, content=sse_body(ANTHROPIC_OK[:7] + [
            ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})]))

    events = collect(make(AnthropicProvider, overloaded))
    assert text_of(events) == "Năm 938 "  # phần đã nhận vẫn được giữ
    assert only_error(events).error.code == "overloaded"

    refusal = ANTHROPIC_OK[:5] + [
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "refusal"}, "usage": {"output_tokens": 3}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    err = only_error(collect(make(AnthropicProvider, lambda r: httpx.Response(200, content=sse_body(refusal)))))
    assert err.error.code == "refused"


def test_anthropic_truncated_stream_is_interrupted():
    events = collect(make(AnthropicProvider, lambda r: httpx.Response(200, content=sse_body(ANTHROPIC_OK[:7]))))
    assert only_error(events).error.code == "interrupted"


def test_max_tokens_finish_reason():
    body = ANTHROPIC_OK[:7] + [
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "max_tokens"}, "usage": {"output_tokens": 9}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    events = collect(make(AnthropicProvider, lambda r: httpx.Response(200, content=sse_body(body))))
    assert events[-1].type == "usage" and events[-1].finish_reason == "length"


# ================================================================== OpenAI

OPENAI_OK = [
    ("response.created", {"type": "response.created", "sequence_number": 0, "response": {"id": "resp_1"}}),
    ("response.reasoning_summary_text.delta", {"type": "response.reasoning_summary_text.delta", "delta": "Suy luận", "sequence_number": 1}),
    ("response.output_text.delta", {"type": "response.output_text.delta", "delta": "Huế ", "sequence_number": 2}),
    ("response.output_text.delta", {"type": "response.output_text.delta", "delta": "[2]", "sequence_number": 3}),
    ("response.completed", {"type": "response.completed", "sequence_number": 4, "response": {"usage": {
        "input_tokens": 300, "input_tokens_details": {"cached_tokens": 100},
        "output_tokens": 50, "output_tokens_details": {"reasoning_tokens": 20}, "total_tokens": 350}}}),
]


def test_openai_stream_and_request():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=sse_body(OPENAI_OK))

    events = collect(make(OpenAIProvider, handler), model="gpt-6.1-sol", max_output_tokens=777)
    assert seen["url"] == "https://api.openai.com/v1/responses"
    assert seen["auth"] == f"Bearer {KEYS['openai']}"
    b = seen["body"]
    assert b["model"] == "gpt-6.1-sol" and b["stream"] is True and b["store"] is False
    assert b["instructions"] == "Hệ thống" and b["max_output_tokens"] == 777
    assert b["input"][1] == {"role": "assistant", "content": "Chào bạn"}
    assert "reasoning" not in b  # model không hỗ trợ suy luận -> bỏ qua tham số

    assert [e.type for e in events] == ["thinking", "token", "token", "usage"]
    assert text_of(events) == "Huế [2]"
    u = events[-1].usage
    assert (u.input_tokens, u.output_tokens, u.thinking_tokens, u.cached_input_tokens) == (300, 50, 20, 100)


@pytest.mark.parametrize(
    "status, err, code",
    [
        (401, {"message": "Incorrect API key provided: sk-proj-SECRET***", "type": "invalid_request_error", "code": "invalid_api_key"}, "auth"),
        (429, {"message": "You exceeded your current quota", "type": "insufficient_quota", "code": "insufficient_quota"}, "quota"),
        (429, {"message": "Rate limit reached", "type": "requests", "code": "rate_limit_exceeded"}, "rate_limit"),
        (404, {"message": "The model does not exist", "type": "invalid_request_error", "code": "model_not_found"}, "model_not_found"),
        (400, {"message": "too long", "type": "invalid_request_error", "code": "context_length_exceeded"}, "context_too_long"),
        (400, {"message": "Unsupported parameter", "type": "invalid_request_error", "code": None}, "bad_request"),
    ],
)
def test_openai_http_errors(status, err, code):
    p = make(OpenAIProvider, lambda r: httpx.Response(status, json={"error": err}))
    e = only_error(collect(p))
    assert e.error.code == code
    assert_no_secret(p, e)


def test_openai_failed_incomplete_and_error_events():
    failed = OPENAI_OK[:3] + [("response.failed", {"type": "response.failed", "response": {"error": {"code": "server_error", "message": "boom"}}})]
    e = collect(make(OpenAIProvider, lambda r: httpx.Response(200, content=sse_body(failed))))
    assert text_of(e) == "Huế " and only_error(e).error.code == "server"

    err_ev = OPENAI_OK[:1] + [("error", {"type": "error", "code": "rate_limit_exceeded", "message": "slow", "sequence_number": 1})]
    assert only_error(collect(make(OpenAIProvider, lambda r: httpx.Response(200, content=sse_body(err_ev))))).error.code == "rate_limit"

    incomplete = OPENAI_OK[:3] + [("response.incomplete", {"type": "response.incomplete", "response": {
        "incomplete_details": {"reason": "max_output_tokens"}, "usage": {"input_tokens": 1, "output_tokens": 2}}})]
    e = collect(make(OpenAIProvider, lambda r: httpx.Response(200, content=sse_body(incomplete))))
    assert e[-1].type == "usage" and e[-1].finish_reason == "length"

    filtered = OPENAI_OK[:1] + [("response.incomplete", {"type": "response.incomplete", "response": {"incomplete_details": {"reason": "content_filter"}}})]
    assert only_error(collect(make(OpenAIProvider, lambda r: httpx.Response(200, content=sse_body(filtered))))).error.code == "refused"


# ================================================================== Gemini

GEMINI_OK = [
    (None, {"candidates": [{"content": {"role": "model", "parts": [{"text": "Nghĩ...", "thought": True}]}}]}),
    (None, {"candidates": [{"content": {"role": "model", "parts": [{"text": "Thăng Long "}]}}]}),
    (None, {"candidates": [{"content": {"role": "model", "parts": [{"text": "[3]"}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 30, "thoughtsTokenCount": 70,
                              "cachedContentTokenCount": 0, "totalTokenCount": 600}}),
]


def test_gemini_stream_and_request():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=sse_body(GEMINI_OK))

    events = collect(make(GeminiProvider, handler), model="gemini-3.8-flash", max_output_tokens=999)
    assert seen["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:streamGenerateContent?alt=sse"
    )
    assert KEYS["gemini"] not in seen["url"]  # key ở header, không ở URL (không lọt vào log)
    assert seen["key"] == KEYS["gemini"]
    b = seen["body"]
    assert [c["role"] for c in b["contents"]] == ["user", "model", "user"]
    assert b["systemInstruction"] == {"parts": [{"text": "Hệ thống"}]}
    assert b["generationConfig"] == {"maxOutputTokens": 999}  # không suy luận -> không có thinkingConfig

    assert [e.type for e in events] == ["thinking", "token", "token", "usage"]
    assert text_of(events) == "Thăng Long [3]"
    u = events[-1].usage
    assert (u.input_tokens, u.output_tokens, u.thinking_tokens) == (500, 100, 70)


@pytest.mark.parametrize(
    "status, err, code",
    [
        (400, {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT",
               "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_INVALID"}]}, "auth"),
        (403, {"code": 403, "message": "Your API key was reported as leaked.", "status": "PERMISSION_DENIED"}, "auth"),
        (403, {"code": 403, "message": "Your project has been denied access.", "status": "PERMISSION_DENIED"}, "permission"),
        (429, {"code": 429, "message": "Resource has been exhausted (e.g. check quota).", "status": "RESOURCE_EXHAUSTED"}, "rate_limit"),
        (429, {"code": 429, "message": "Your prepay credits are depleted.", "status": "RESOURCE_EXHAUSTED"}, "quota"),
        (404, {"code": 404, "message": "models/gemini-x is not found", "status": "NOT_FOUND"}, "model_not_found"),
        (400, {"code": 400, "message": "The input token count exceeds the maximum number of tokens allowed", "status": "INVALID_ARGUMENT"}, "context_too_long"),
    ],
)
def test_gemini_http_errors(status, err, code):
    p = make(GeminiProvider, lambda r: httpx.Response(status, json={"error": err}))
    e = only_error(collect(p))
    assert e.error.code == code


def test_gemini_unavailable_retry_uses_retry_info(monkeypatch):
    import app.providers.base as base
    waits = []

    async def fake_sleep(s):
        waits.append(s)

    monkeypatch.setattr(base.asyncio, "sleep", fake_sleep)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": {"code": 503, "message": "The model is overloaded.", "status": "UNAVAILABLE",
                                                       "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "2s"}]}})
        return httpx.Response(200, content=sse_body(GEMINI_OK))

    events = collect(make(GeminiProvider, handler))
    assert len(calls) == 2 and waits == [2.0]
    assert text_of(events) == "Thăng Long [3]"


def test_gemini_blocked_prompt_and_safety_finish():
    blocked = [(None, {"promptFeedback": {"blockReason": "PROHIBITED_CONTENT"}})]
    assert only_error(collect(make(GeminiProvider, lambda r: httpx.Response(200, content=sse_body(blocked))))).error.code == "refused"
    safety = [(None, {"candidates": [{"content": {"parts": [{"text": "x"}]}, "finishReason": "SAFETY"}]})]
    assert only_error(collect(make(GeminiProvider, lambda r: httpx.Response(200, content=sse_body(safety))))).error.code == "refused"
    no_finish = GEMINI_OK[:2]
    assert only_error(collect(make(GeminiProvider, lambda r: httpx.Response(200, content=sse_body(no_finish))))).error.code == "interrupted"


# ================================================================== lỗi mạng, key, lớp chung


@pytest.mark.parametrize("cls", [AnthropicProvider, OpenAIProvider, GeminiProvider])
def test_missing_key_never_calls_network(cls):
    def handler(request):
        raise AssertionError("không được gọi mạng khi thiếu key")

    p = make(cls, handler, key="")
    assert not p.available
    e = only_error(collect(p))
    assert e.error.code == "missing_key"
    # Hướng dẫn người dùng vào Cài đặt; không lộ tên biến / tệp cấu hình.
    assert "Cài đặt" in e.text and cls.key_env not in e.text and ".env" not in e.text


@pytest.mark.parametrize("cls", [AnthropicProvider, OpenAIProvider, GeminiProvider])
def test_timeout_and_connection_errors(cls, monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)

    def timeout(request):
        raise httpx.ReadTimeout("read timed out", request=request)

    e = only_error(collect(make(cls, timeout)))
    assert e.error.code == "timeout" and "quá lâu" in e.text

    calls = []

    def refused(request):
        calls.append(1)
        raise httpx.ConnectError("[WinError 10061] connection refused", request=request)

    e = only_error(collect(make(cls, refused)))
    assert e.error.code == "connection" and "Internet" in e.text
    assert len(calls) == 3  # lỗi kết nối được thử lại


def test_redact_hides_keys():
    text = f"bad key {KEYS['openai']} and AIzaSyABCDEFGHIJKLMNOPQRSTUVW and sk-ant-xyzxyzxyzxyz"
    out = redact(text, KEYS["openai"])
    assert "SECRET" not in out and "AIzaSy" not in out and "sk-ant-xyz" not in out


def test_registry_hides_providers_without_key(tmp_path):
    f = tmp_path / "models.json"
    f.write_text(json.dumps({"models": [
        {"provider": "gemini", "model": "g-1", "reasoning_levels": ["off", "low"], "default_reasoning": "low"},
        {"provider": "openai", "model": "o-1"},
        {"provider": "anthropic", "model": "a-1", "options": {"fallbacks": "default"}},
        {"provider": "bogus", "model": "x"},
        {"provider": "openai", "model": "o-1"},
    ]}), encoding="utf-8")
    reg = ModelRegistry(build_providers({"OPENAI_API_KEY": "sk-test-123456789", "ANTHROPIC_API_KEY": " "}), f)
    assert [m.id for m in reg.all_models()] == ["gemini:g-1", "openai:o-1", "anthropic:a-1"]
    assert len(reg.errors) == 2  # provider sai + trùng id
    assert [m.id for m in reg.available_models()] == ["openai:o-1"]
    assert reg.default_model().id == "openai:o-1"

    info, provider = reg.resolve(None)
    assert info.id == "openai:o-1" and provider.id == "openai"
    assert reg.resolve("o-1")[0].id == "openai:o-1"  # chỉ ghi tên model cũng được
    with pytest.raises(ModelError) as ei:
        reg.resolve("gemini:g-1")
    assert ei.value.code == "missing_key" and "Google Gemini" in ei.value.message
    with pytest.raises(ModelError) as ei:
        reg.resolve("khong-co")
    assert ei.value.code == "unknown_model"

    g = reg.all_models()[0]
    assert g.pick_reasoning("low") == "low"
    assert g.pick_reasoning("high") == "low"  # không hỗ trợ -> mặc định
    assert g.pick_reasoning(None) == "low"


def test_registry_reloads_and_survives_broken_file(tmp_path):
    import os
    import time

    f = tmp_path / "models.json"
    f.write_text(json.dumps({"models": [{"provider": "openai", "model": "o-1"}]}), encoding="utf-8")
    reg = ModelRegistry(build_providers({"OPENAI_API_KEY": "sk-test-123456789"}), f)
    assert [m.id for m in reg.all_models()] == ["openai:o-1"]

    f.write_text("{ hỏng", encoding="utf-8")
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert [m.id for m in reg.all_models()] == ["openai:o-1"]  # giữ cấu hình cũ
    assert "lỗi cú pháp" in reg.errors[0]

    f.write_text(json.dumps({"default": "openai:o-2", "models": [
        {"provider": "openai", "model": "o-1"}, {"provider": "openai", "model": "o-2"}]}), encoding="utf-8")
    os.utime(f, (time.time() + 10, time.time() + 10))
    assert reg.default_model().id == "openai:o-2" and reg.errors == []

    reg_none = ModelRegistry(build_providers({}), f)
    with pytest.raises(ModelError) as ei:
        reg_none.resolve(None)
    assert ei.value.code == "no_models"


def test_bundled_models_json_is_valid():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    models = reg.all_models()
    assert reg.errors == [] and len(models) >= 3
    assert {m.provider for m in models} == {"gemini", "openai", "anthropic", "deepseek", "xai", "openrouter", "groq", "kimi", "qwen", "zai", "minimax", "meta",
                                              "commandcode", "mai", "perplexity", "mistral",
                                              "cohere", "cerebras", "nvidia", "together"}
    # Model đọc được ảnh/PDF scan (OCR) chỉ thuộc hãng nhận tệp đính kèm.
    for m in models:
        if m.vision:
            assert reg.providers[m.provider].attachment_types, m.id
