"""Provider mới (DeepSeek, Groq) và tính năng tiết kiệm chi phí của provider cũ
(prompt cache, tệp đính kèm cho OCR, API đếm token) - tất cả với máy chủ giả."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from test_providers import KEYS, collect, info, make, only_error, sse_body, text_of

from app.providers.anthropic import AnthropicProvider
from app.providers.base import Attachment, ChatMessage
from app.providers.errors import redact
from app.providers.gemini import GeminiProvider
from app.providers.openai import OpenAIProvider
from app.providers.openai_compat import DeepSeekProvider, GroqProvider
from app.providers.reasoning import map_reasoning

KEYS.update({"deepseek": "sk-deepseekSECRETSECRET1", "groq": "gsk_GROQSECRETSECRET123"})


def chat_chunks(*deltas, usage=None, finish="stop", extra_usage_key="usage"):
    events = []
    for d in deltas:
        events.append((None, {"choices": [{"index": 0, "delta": d, "finish_reason": None}]}))
    last = {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}
    if usage is not None:
        if extra_usage_key == "x_groq":
            last["x_groq"] = {"usage": usage}
        else:
            last["usage"] = usage
    events.append((None, last))
    events.append((None, "[DONE]"))
    return sse_body(events)


# ================================================================== DeepSeek


def test_deepseek_stream_reasoning_usage_and_request():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=chat_chunks(
            {"reasoning_content": "Suy nghĩ"}, {"content": "Năm 938 "}, {"content": "[1]."},
            usage={"prompt_tokens": 1000, "completion_tokens": 50, "prompt_cache_hit_tokens": 800,
                   "completion_tokens_details": {"reasoning_tokens": 20}}))

    p = make(DeepSeekProvider, handler)
    m = info("deepseek", "deepseek-flash", reasoning=True, levels=("off", "low", "medium", "high"))
    events = collect(p, m, "medium")
    assert text_of(events) == "Năm 938 [1]."
    assert [e.text for e in events if e.type == "thinking"] == ["Suy nghĩ"]
    u = events[-1].usage
    assert (u.input_tokens, u.output_tokens, u.cached_input_tokens, u.thinking_tokens) == (1000, 50, 800, 20)
    assert seen["url"] == "https://api.deepseek.com/chat/completions"
    assert seen["auth"] == f"Bearer {KEYS['deepseek']}"
    body = seen["body"]
    assert body["messages"][0] == {"role": "system", "content": "Hệ thống"}
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["stream"] is True and "max_tokens" in body
    # "Vừa" -> DeepSeek chỉ có low/high/max: high.
    assert body["thinking"] == {"type": "enabled"} and body["reasoning_effort"] == "high"


def test_deepseek_off_disables_thinking():
    m = info("deepseek", "deepseek-flash", reasoning=True, levels=("off", "low", "high"))
    plan = map_reasoning("deepseek", m, "off")
    assert plan.params == {"thinking": {"type": "disabled"}}


@pytest.mark.parametrize("status,payload,code", [
    (401, {"error": {"message": "Authentication Fails", "type": "authentication_error"}}, "auth"),
    (402, {"error": {"message": "Insufficient Balance", "type": "insufficient_balance"}}, "quota"),
    (422, {"error": {"message": "bad param"}}, "bad_request"),
    (429, {"error": {"message": "too many"}}, "rate_limit"),
    (503, {"error": {"message": "busy"}}, "overloaded"),
])
def test_deepseek_http_errors(status, payload, code, monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    p = make(DeepSeekProvider, lambda r: httpx.Response(status, json=payload))
    e = only_error(collect(p, "deepseek-flash"))
    assert e.error.code == code
    assert KEYS["deepseek"] not in e.text and KEYS["deepseek"] not in e.error.detail


def test_deepseek_truncated_stream_is_interrupted(monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    body = sse_body([(None, {"choices": [{"index": 0, "delta": {"content": "Dở"}, "finish_reason": None}]})])
    e = only_error(collect(make(DeepSeekProvider, lambda r: httpx.Response(200, content=body)), "deepseek-flash"))
    assert e.error.code == "interrupted"


# ================================================================== Groq


def test_groq_reasoning_params_and_x_groq_usage():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        seen["url"] = str(request.url)
        return httpx.Response(200, content=chat_chunks(
            {"reasoning": "nghĩ"}, {"content": "OK"},
            usage={"prompt_tokens": 10, "completion_tokens": 3, "prompt_tokens_details": {"cached_tokens": 4}},
            extra_usage_key="x_groq"))

    p = make(GroqProvider, handler)
    m = info("groq", "openai/gpt-oss-20b", reasoning=True, levels=("low", "medium", "high"))
    events = collect(p, m, "high")
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert seen["body"]["reasoning_effort"] == "high" and seen["body"]["include_reasoning"] is True
    assert seen["body"]["max_completion_tokens"] > 0 and seen["body"]["stream_options"] == {"include_usage": True}
    assert [e.text for e in events if e.type == "thinking"] == ["nghĩ"]
    assert events[-1].usage.input_tokens == 10 and events[-1].usage.cached_input_tokens == 4

    # Model qwen (options.groq_reasoning_format): dùng reasoning_format thay vì include_reasoning.
    q = info("groq", "qwen/qwen3.8-27b", reasoning=True, levels=("off", "low", "high"),
             options={"groq_reasoning_format": "parsed"})
    plan = map_reasoning("groq", q, "off")
    assert plan.params == {"reasoning_effort": "none", "reasoning_format": "hidden"}


def test_groq_request_too_large_for_free_tier_is_not_retried(monkeypatch):
    import app.providers.base as base
    monkeypatch.setattr(base, "_backoff", lambda attempt, ra: 0)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(413, headers={"retry-after": "1"}, json={"error": {
            "message": "Request too large for model `openai/gpt-oss-20b` ... on tokens per minute (TPM): "
                       "Limit 8000, Requested 30074", "type": "tokens", "code": "rate_limit_exceeded"}})

    e = only_error(collect(make(GroqProvider, handler), "openai/gpt-oss-20b"))
    assert e.error.code == "too_large_for_plan" and "giới hạn token mỗi phút" in e.text
    assert len(calls) == 1


def test_groq_drops_images_for_text_only_model():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=chat_chunks({"content": "x"}, usage={"prompt_tokens": 1, "completion_tokens": 1}))

    p = make(GroqProvider, handler)
    msg = ChatMessage("user", "đọc", attachments=(Attachment("image/png", b"\x89PNG", "a.png"),))

    async def run(model):
        return [e async for e in p.stream_chat([msg], "", model)]

    asyncio.run(run(info("groq", "openai/gpt-oss-20b")))
    assert seen["body"]["messages"][-1]["content"] == "đọc"
    vision = info("groq", "qwen/qwen3.8-27b")
    vision = vision.__class__(**{**vision.__dict__, "vision": True})
    asyncio.run(run(vision))
    parts = seen["body"]["messages"][-1]["content"]
    assert parts[0] == {"type": "text", "text": "đọc"} and parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


# ================================================================== prompt cache + tệp đính kèm


def _capture(cls, ok_body):
    seen = {}

    def handler(request):
        seen.setdefault("bodies", []).append(json.loads(request.content))
        seen["url"] = str(request.url)
        return httpx.Response(200, content=ok_body)

    return make(cls, handler), seen


def _run(p, messages, model):
    async def go():
        return [e async for e in p.stream_chat(messages, "Hệ thống", model)]
    return asyncio.run(go())


def test_anthropic_cache_breakpoint_after_sources_and_pdf_attachment():
    from test_providers import ANTHROPIC_OK

    p, seen = _capture(AnthropicProvider, sse_body(ANTHROPIC_OK))
    msg = ChatMessage("user", "<question>?</question>", cache_prefix="<sources>...</sources>",
                      attachments=(Attachment("application/pdf", b"%PDF-1.4", "scan.pdf"),))
    events = _run(p, [msg], info("anthropic", "claude-haiku-5-5"))
    blocks = seen["bodies"][0]["messages"][0]["content"]
    assert blocks[0]["type"] == "document" and blocks[0]["source"]["media_type"] == "application/pdf"
    assert blocks[1] == {"type": "text", "text": "<sources>...</sources>", "cache_control": {"type": "ephemeral"}}
    assert blocks[2] == {"type": "text", "text": "<question>?</question>"}  # câu hỏi sau điểm cache
    u = events[-1].usage
    assert u.cached_input_tokens == 20 and u.cache_write_tokens == 5 and u.input_tokens == 125


def test_openai_explicit_cache_only_when_enabled():
    ok = sse_body([(None, {"type": "response.completed", "response": {"usage": {
        "input_tokens": 100, "output_tokens": 5,
        "input_tokens_details": {"cached_tokens": 60, "cache_write_tokens": 30}}}})])
    p, seen = _capture(OpenAIProvider, ok)
    msg = ChatMessage("user", "Q?", cache_prefix="<sources/>")
    events = _run(p, [msg], info("openai", "gpt-6.1-sol", options={"explicit_cache": True}))
    body = seen["bodies"][0]
    assert body["prompt_cache_options"] == {"mode": "explicit"}
    parts = body["input"][0]["content"]
    assert parts[0] == {"type": "input_text", "text": "<sources/>", "prompt_cache_breakpoint": {"mode": "explicit"}}
    assert parts[1] == {"type": "input_text", "text": "Q?"}
    assert events[-1].usage.cache_write_tokens == 30 and events[-1].usage.cached_input_tokens == 60

    _run(p, [msg], info("openai", "gpt-5"))  # model cũ: OpenAI tự cache, không gửi tham số mới
    body = seen["bodies"][1]
    assert "prompt_cache_options" not in body
    assert all("prompt_cache_breakpoint" not in x for x in body["input"][0]["content"])


def test_gemini_attachments_and_prefix_joined():
    ok = sse_body([(None, {"candidates": [{"content": {"parts": [{"text": "chữ"}]}, "finishReason": "STOP"}],
                           "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 1}})])
    p, seen = _capture(GeminiProvider, ok)
    msg = ChatMessage("user", "Q?", cache_prefix="NGUON",
                      attachments=(Attachment("image/png", b"\x89PNG", "a.png"),))
    _run(p, [msg], info("gemini", "gemini-3.8-flash"))
    body = seen["bodies"][0]
    parts = body["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/png"
    assert parts[1] == {"text": "NGUON\n\nQ?"}
    assert body["generationConfig"]["mediaResolution"] == "MEDIA_RESOLUTION_MEDIUM"


# ================================================================== đếm token chính xác


@pytest.mark.parametrize("cls,path,response,expected", [
    (AnthropicProvider, "/v1/messages/count_tokens", {"input_tokens": 1234}, 1234),
    (OpenAIProvider, "/v1/responses/input_tokens", {"object": "response.input_tokens", "input_tokens": 777}, 777),
    (GeminiProvider, ":countTokens", {"totalTokens": 4321}, 4321),
])
def test_count_tokens_endpoints(cls, path, response, expected):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=response)

    p = make(cls, handler)
    msgs = [ChatMessage("user", "Q?", cache_prefix="<sources/>")]
    n = asyncio.run(p.count_tokens(msgs, "Hệ thống", info(cls.id, "m-1")))
    assert n == expected
    assert path in seen["url"]
    assert "stream" not in json.dumps(seen["body"])
    if cls is GeminiProvider:
        assert "generateContentRequest" in seen["body"]


def test_count_tokens_error_raises_abort():
    from app.providers.base import _Abort

    p = make(AnthropicProvider, lambda r: httpx.Response(401, json={"error": {"type": "authentication_error"}}))
    with pytest.raises(_Abort) as ei:
        asyncio.run(p.count_tokens([ChatMessage("user", "x")], "", info("anthropic")))
    assert ei.value.err.code == "auth"


def test_providers_without_count_api():
    assert not DeepSeekProvider("k").can_count_tokens and not GroqProvider("k").can_count_tokens
    assert asyncio.run(DeepSeekProvider("k").count_tokens([], "", info("deepseek"))) is None


def test_redact_new_key_formats():
    text = "gsk_ABCDEFGH12345678 github_pat_11ABCDEFG0123456789 ghp_ABCDEFGH12345 sk-deepseek12345678"
    out = redact(text)
    assert "gsk_" not in out and "github_pat_" not in out and "ghp_" not in out and "sk-deep" not in out
