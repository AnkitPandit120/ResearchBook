"""Nhà cung cấp Perplexity (Orchestrator API) và Mistral AI.

Tất cả chạy với máy chủ giả (httpx.MockTransport) - KHÔNG gọi API thật.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from test_providers import KEYS, info, make, only_error, sse_body, text_of

from app.providers.base import Attachment, ChatMessage
from app.providers.openai_compat import MistralProvider, PerplexityProvider
from app.providers.reasoning import map_reasoning, validate_native
from app.providers.registry import PROVIDER_CLASSES, ModelRegistry, build_providers

KEYS.update({"perplexity": "pplx-SECRETSECRETSECRET1234", "mistral": "mistSECRETSECRETSECRET5678"})


def recorder(body=None, status=200, json_body=None):
    seen: list[dict] = []

    def handler(request: httpx.Request):
        seen.append({"url": str(request.url), "headers": dict(request.headers),
                     "body": json.loads(request.content) if request.content else None})
        if json_body is not None:
            return httpx.Response(status, json=json_body)
        return httpx.Response(status, content=body)
    return seen, handler


def stream(p, model, level=None, messages=None):
    async def go():
        return [e async for e in p.stream_chat(messages or [ChatMessage("user", "Hỏi")], "Hệ thống", model, level)]
    return asyncio.run(go())


def chunks(*deltas, usage=None):
    events = [(None, {"choices": [{"index": 0, "delta": d, "finish_reason": None}]}) for d in deltas]
    events.append((None, {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                          **({"usage": usage} if usage else {})}))
    events.append((None, "[DONE]"))
    return sse_body(events)


def test_registered():
    assert PROVIDER_CLASSES["perplexity"] is PerplexityProvider and PerplexityProvider.key_env == "PERPLEXITY_API_KEY"
    assert PROVIDER_CLASSES["mistral"] is MistralProvider and MistralProvider.key_env == "MISTRAL_API_KEY"
    providers = build_providers({"PERPLEXITY_API_KEY": "pplx-123456789", "MISTRAL_API_KEY": "m-123456789"})
    assert providers["perplexity"].available and providers["mistral"].available


def test_bundled_models():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    assert reg.errors == []
    for pid in ("perplexity", "mistral"):
        models = [m for m in reg.all_models() if m.provider == pid]
        assert models and all(m.price and m.price.input > 0 for m in models), pid
        for m in models:
            for lv in m.reasoning_levels:
                assert validate_native(pid, map_reasoning(pid, m, lv).native) is None, (m.id, lv)
    by = {m.id: m for m in reg.all_models()}
    assert [m.model for m in reg.all_models() if m.provider == "perplexity"][0] == "perplexity/hydra-1-flash"
    # Mistral 5: luôn suy luận, chỉ nhận low | high | max.
    m5 = by["mistral:mistral-5-flash"]
    assert "off" not in m5.reasoning_levels
    assert {map_reasoning("mistral", m5, lv).native for lv in m5.reasoning_levels} == {"low", "high", "max"}
    assert map_reasoning("mistral", by["mistral:mistral-small-2603"], "off").params == {"reasoning_effort": "none"}


# ------------------------------------------------------------------ Perplexity


def test_perplexity_request_and_reasoning():
    seen, handler = recorder(chunks({"reasoning_content": "Nghĩ"}, {"content": "Năm 938 [1]."},
                                    usage={"prompt_tokens": 50, "completion_tokens": 9,
                                           "prompt_tokens_details": {"cached_tokens": 20}}))
    p = make(PerplexityProvider, handler)
    m = info("perplexity", "perplexity/hydra-1-flash", reasoning=True, levels=("off", "low", "medium", "high"))
    events = stream(p, m, "medium")
    assert text_of(events) == "Năm 938 [1]." and [e.text for e in events if e.type == "thinking"] == ["Nghĩ"]
    req = seen[-1]
    assert req["url"] == "https://api.perplexity.ai/orchestrator/v1/chat/completions"
    assert req["headers"]["authorization"] == f"Bearer {KEYS['perplexity']}"
    b = req["body"]
    assert b["model"] == "perplexity/hydra-1-flash" and b["reasoning_effort"] == "medium"
    assert b["stream_options"] == {"include_usage": True}
    assert "tools" not in b and "web_search_options" not in b  # không tìm web
    assert events[-1].usage.cached_input_tokens == 20
    stream(p, m, "off")
    assert seen[-1]["body"]["reasoning_effort"] == "none"


def test_perplexity_key_check_and_models():
    listing = {"object": "list", "data": [
        {"id": "perplexity/glm-5.3", "object": "model", "owned_by": "perplexity",
         "pricing": {"input": 1.4, "output": 4.4, "cache_read": 0.26, "unit": "usd_per_1m_tokens"}}]}
    seen, handler = recorder(json_body=listing)
    p = make(PerplexityProvider, handler)
    asyncio.run(p.verify_key())
    assert seen[-1]["url"] == "https://api.perplexity.ai/orchestrator/v1/models"
    models = asyncio.run(p.list_remote_models())
    assert models[0]["model"] == "perplexity/glm-5.3"
    assert models[0]["price"] == {"input": 1.4, "output": 4.4, "cached_input": 0.26}


@pytest.mark.parametrize("status, payload, code", [
    (401, {"error": {"type": "invalid_api_key", "message": "Invalid API key", "code": 401}}, "auth"),
    (402, {"error": {"type": "invalid_request_error", "message": "The model 'anthropic/claude-opus-5-5' requires "
                     "usage tier 2 or higher, and your organization is on tier 1."}}, "permission"),
    (402, {"error": {"type": "invalid_request_error", "message": "Insufficient credits"}}, "quota"),
    (404, {"error": {"type": "invalid_request_error", "message": "Invalid model 'x/y'."}}, "model_not_found"),
    (429, {"error": {"type": "rate_limit_error", "message": "Rate limited"}}, "rate_limit"),
])
def test_perplexity_errors(status, payload, code):
    _seen, handler = recorder(status=status, json_body=payload)
    err = only_error(stream(make(PerplexityProvider, handler), info("perplexity", "x/y")))
    assert err.error.code == code and KEYS["perplexity"] not in err.text


# ------------------------------------------------------------------ Mistral


def test_mistral_thinking_chunks_and_request():
    body = chunks(
        {"role": "assistant", "content": [{"type": "thinking", "thinking": [{"type": "text", "text": "Nghĩ "}]}]},
        {"content": [{"type": "thinking", "thinking": [{"type": "text", "text": "tiếp"}]}]},
        {"content": [{"type": "thinking", "thinking": [], "closed": True}, {"type": "text", "text": "Năm "}]},
        {"content": "938 [1]."},
        usage={"prompt_tokens": 70, "completion_tokens": 30, "prompt_tokens_details": {"cached_tokens": 10}},
    )
    seen, handler = recorder(body)
    p = make(MistralProvider, handler)
    m = info("mistral", "mistral-5-flash", reasoning=True, levels=("low", "medium", "high"),
             reasoning_map={"low": "low", "medium": "high", "high": "max"})
    msgs = [ChatMessage("user", "Ảnh này là gì?", attachments=[Attachment(mime="image/png", data=b"PNG")])]
    events = stream(p, m, "high", msgs)
    assert "".join(e.text for e in events if e.type == "thinking") == "Nghĩ tiếp"
    assert text_of(events) == "Năm 938 [1]."
    assert events[-1].usage.input_tokens == 70 and events[-1].usage.cached_input_tokens == 10
    req = seen[-1]
    assert req["url"] == "https://api.mistral.ai/v1/chat/completions"
    assert req["headers"]["authorization"] == f"Bearer {KEYS['mistral']}"
    b = req["body"]
    assert b["reasoning_effort"] == "max" and b["max_tokens"] > 0
    assert "stream_options" not in b and "max_completion_tokens" not in b and "temperature" not in b
    # Model không có thị giác: ảnh bị bỏ, chỉ gửi chữ.
    assert b["messages"][1]["content"] == "Ảnh này là gì?"


def test_mistral_image_url_is_string():
    seen, handler = recorder(chunks({"content": "OK"}))
    p = make(MistralProvider, handler)
    m = info("mistral", "mistral-large-4")
    m = m.__class__(**{**m.__dict__, "vision": True})
    stream(p, m, None, [ChatMessage("user", "Ảnh?", attachments=[Attachment(mime="image/png", data=b"PNG")])])
    parts = seen[-1]["body"]["messages"][1]["content"]
    assert parts[1]["type"] == "image_url" and parts[1]["image_url"].startswith("data:image/png;base64,")


def test_mistral_remote_models():
    listing = {"object": "list", "data": [
        {"id": "mistral-large-4", "max_context_length": 1000000,
         "capabilities": {"completion_chat": True, "vision": True}},
        {"id": "mistral-embed", "capabilities": {"completion_chat": False}},
    ]}
    p = make(MistralProvider, lambda req: httpx.Response(200, json=listing))
    models = asyncio.run(p.list_remote_models())
    assert [m["model"] for m in models] == ["mistral-large-4"]
    assert models[0]["vision"] and models[0]["context_window"] == 1000000
    assert p.key_check_request()[0] == "https://api.mistral.ai/v1/models"


@pytest.mark.parametrize("status, payload, code", [
    (401, {"detail": "Unauthorized"}, "auth"),
    (401, {"message": "Unauthorized", "request_id": "abc"}, "auth"),
    (422, {"detail": [{"msg": "Input should be 'low', 'high' or 'max'", "loc": ["body", "reasoning_effort"]}]},
     "bad_request"),
    (400, {"object": "error", "message": "Invalid model: abc", "type": "invalid_model", "code": "1500"},
     "model_not_found"),
    (429, {"message": "Requests rate limit exceeded"}, "rate_limit"),
])
def test_mistral_errors(status, payload, code):
    _seen, handler = recorder(status=status, json_body=payload)
    err = only_error(stream(make(MistralProvider, handler), info("mistral", "abc")))
    assert err.error.code == code and KEYS["mistral"] not in err.text
