"""Nhà cung cấp Command Code (cổng API nhiều hãng) và Microsoft AI - MAI (qua Microsoft Foundry).

Tất cả chạy với máy chủ giả (httpx.MockTransport) - KHÔNG gọi API thật.
"""

from __future__ import annotations

import asyncio
import json
import os

import httpx
import pytest
from test_providers import KEYS, info, make, only_error, sse_body, text_of

from app.config import ENV_FILE
from app.main import app
from app.providers.base import ChatMessage
from app.providers.openai_compat import CommandCodeProvider, MAIProvider, mai_endpoint, session_id
from app.providers.reasoning import map_reasoning, validate_native
from app.providers.registry import PROVIDER_CLASSES, ModelRegistry, build_providers, get_registry

KEYS.update({"commandcode": "user_SECRETSECRETSECRET123", "mai": "0a1b2c3dSECRETSECRETSECRET4e5f"})
ENDPOINT = "https://rb-test.services.ai.azure.com"


def chunks(*deltas, usage=None, finish="stop"):
    events = [(None, {"choices": [{"index": 0, "delta": d, "finish_reason": None}]}) for d in deltas]
    events.append((None, {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}))
    if usage is not None:
        events.append((None, {"choices": [], "usage": usage}))
    events.append((None, "[DONE]"))
    return sse_body(events)


def recorder(body=None, status=200, json_body=None):
    seen: list[dict] = []

    def handler(request: httpx.Request):
        seen.append({"url": str(request.url), "headers": dict(request.headers),
                     "body": json.loads(request.content) if request.content else None})
        if json_body is not None:
            return httpx.Response(status, json=json_body)
        return httpx.Response(status, content=body or chunks({"content": "OK"},
                                                             usage={"prompt_tokens": 5, "completion_tokens": 1}))
    return seen, handler


def mai(handler, endpoint=ENDPOINT):
    p = MAIProvider(KEYS["mai"], timeout=5, base_url=endpoint)
    p.transport = httpx.MockTransport(handler)
    return p


def stream(p, model, messages, level=None):
    async def go():
        return [e async for e in p.stream_chat(messages, "Hệ thống", model, level)]
    return asyncio.run(go())


# ------------------------------------------------------------------ đăng ký


def test_registered_with_key_env():
    assert PROVIDER_CLASSES["commandcode"] is CommandCodeProvider and CommandCodeProvider.key_env == "COMMANDCODE_API_KEY"
    assert PROVIDER_CLASSES["mai"] is MAIProvider and MAIProvider.key_env == "MAI_API_KEY"
    providers = build_providers({"COMMANDCODE_API_KEY": "user_1234567890", "MAI_API_KEY": "abc1234567890"})
    assert providers["commandcode"].available
    # MAI cần cả key lẫn endpoint riêng (Microsoft Foundry).
    assert not providers["mai"].available and providers["mai"].base_url == ""
    providers = build_providers({"MAI_API_KEY": "abc1234567890", "MAI_BASE_URL": ENDPOINT + "/mai/v1/"})
    assert providers["mai"].available and providers["mai"].base_url == ENDPOINT + "/mai/v1"


@pytest.mark.parametrize("raw, root", [
    (ENDPOINT, ENDPOINT),
    (ENDPOINT + "/", ENDPOINT),
    (ENDPOINT + "/mai/v1", ENDPOINT),
    (ENDPOINT + "/mai/v1/chat/completions", ENDPOINT),
    (ENDPOINT + "/openai/v1/", ENDPOINT),
    ("  https://x.cognitiveservices.azure.com/models  ", "https://x.cognitiveservices.azure.com"),
    ("http://rb-test.services.ai.azure.com", ""),       # chỉ nhận https
    ("rb-test.services.ai.azure.com", ""),
    ("https://evil.com/a?b=1", ""),
    ("", ""),
])
def test_mai_endpoint_normalized(raw, root):
    assert mai_endpoint(raw) == root


def test_bundled_models():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    assert reg.errors == []
    cc = [m for m in reg.all_models() if m.provider == "commandcode"]
    ms = [m for m in reg.all_models() if m.provider == "mai"]
    assert cc[0].model == "deepseek/deepseek-v4.1-flash" and cc[0].cheap
    # Model Claude của Command Code chỉ gọi được qua /messages -> không có trong danh sách.
    assert not any(m.model.startswith("claude") for m in cc)
    assert all(m.price and not m.supports_reasoning for m in cc)
    # Chỉ model Microsoft bán trên Foundry (MAI-Code-2 bản lớn chỉ có trong GitHub Copilot).
    assert [m.model for m in ms] == ["MAI-Code-2-Flash", "MAI-Thinking-1"]
    assert ms[0].cheap and ms[0].supports_reasoning and not ms[1].supports_reasoning
    for m in ms:
        for lv in m.reasoning_levels:
            assert validate_native("mai", map_reasoning("mai", m, lv).native) is None


# ------------------------------------------------------------------ Command Code


def test_commandcode_request_session_id_and_reasoning():
    body = chunks({"reasoning_content": "Nghĩ"}, {"content": "Năm 938 "}, {"content": "[1]."},
                  usage={"prompt_tokens": 100, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 60}})
    seen, handler = recorder(body)
    p = make(CommandCodeProvider, handler)
    m = info("commandcode", "deepseek/deepseek-v4.1-flash")
    first = [ChatMessage("user", "Trận Bạch Đằng năm nào?")]
    events = stream(p, m, first)
    assert text_of(events) == "Năm 938 [1]." and [e.text for e in events if e.type == "thinking"] == ["Nghĩ"]
    req = seen[-1]
    assert req["url"] == "https://api.commandcode.ai/provider/v1/chat/completions"
    assert req["headers"]["authorization"] == f"Bearer {KEYS['commandcode']}"
    b = req["body"]
    assert b["model"] == "deepseek/deepseek-v4.1-flash" and b["stream"] is True
    assert "reasoning_effort" not in b and "reasoning" not in b  # không gửi mức suy luận qua cổng
    sid = req["headers"]["commandcode-session-id"]
    assert sid.startswith("rb-") and 8 < len(sid) <= 256 and "Bạch" not in sid
    # Cùng cuộc trò chuyện (lịch sử gửi lại từ tin đầu) -> cùng mã phiên; cuộc khác -> mã khác.
    stream(p, m, first + [ChatMessage("assistant", "Năm 938."), ChatMessage("user", "Ai chỉ huy?")])
    assert seen[-1]["headers"]["commandcode-session-id"] == sid
    assert session_id([ChatMessage("user", "Câu hỏi khác")]) != sid


def test_commandcode_remote_models_skip_messages_only():
    listing = {"object": "list", "data": [
        {"id": "claude-opus-5-5", "name": "Claude Opus 5.5", "context_length": 1000000,
         "supported_endpoints": ["/messages"]},
        {"id": "deepseek/deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash (latest)", "context_length": 1000000,
         "supported_endpoints": ["/chat/completions", "/responses", "/messages"]},
        {"id": "Qwen/Qwen4-Max", "name": "Qwen 4 Max", "context_length": 1000000},
    ]}
    p = make(CommandCodeProvider, lambda req: httpx.Response(200, json=listing))
    models = asyncio.run(p.list_remote_models())
    assert [m["model"] for m in models] == ["deepseek/deepseek-v4.1-flash", "Qwen/Qwen4-Max"]
    assert models[0]["context_window"] == 1000000 and models[0]["supports_reasoning"] is False
    found = asyncio.run(p.lookup_model("qwen/qwen4-max"))  # không phân biệt hoa/thường
    assert found and found["model"] == "Qwen/Qwen4-Max"
    assert asyncio.run(p.lookup_model("claude-opus-5-5")) is None
    assert p.key_check_request() is None  # không có API kiểm tra key miễn phí


@pytest.mark.parametrize("status, payload, code", [
    (401, {"error": {"type": "authentication_error", "message": "Invalid API key"}}, "auth"),
    (403, {"type": "error", "error": {"type": "permission_error", "message": "MODEL_NOT_IN_PLAN: gpt-6.1-sol"}},
     "permission"),
    (403, {"error": {"code": "upgrade_required", "message": "Upgrade your plan"}}, "permission"),
    (400, {"error": {"message": "You have insufficient credits to make this request. Please purchase more credits.",
                     "type": "invalid_request_error", "code": "BAD_REQUEST"}}, "quota"),
    (429, {"error": {"message": "Usage limit for your plan", "type": "rate_limit_error", "code": "RATE_LIMITED"}},
     "rate_limit"),
    (400, {"error": {"type": "invalid_request_error", "code": "unsupported_model",
                     "message": 'Model "x" is not supported on this endpoint.'}}, "model_not_found"),
])
def test_commandcode_errors(status, payload, code):
    _seen, handler = recorder(status=status, json_body=payload)
    p = make(CommandCodeProvider, handler)
    err = only_error(stream(p, info("commandcode", "x"), [ChatMessage("user", "Hỏi")]))
    assert err.error.code == code and KEYS["commandcode"] not in err.text


# ------------------------------------------------------------------ Microsoft AI (MAI)


def test_mai_request_uses_api_key_header_and_effort():
    seen, handler = recorder(chunks({"content": "Xin chào"}, usage={"prompt_tokens": 9, "completion_tokens": 3}))
    p = mai(handler, ENDPOINT + "/mai/v1")
    m = info("mai", "MAI-Code-2-Flash", reasoning=True, levels=("low", "medium", "high"))
    events = stream(p, m, [ChatMessage("user", "Hỏi")], "high")
    assert text_of(events) == "Xin chào"
    req = seen[-1]
    assert req["url"] == ENDPOINT + "/mai/v1/chat/completions"
    assert req["headers"]["api-key"] == KEYS["mai"] and "authorization" not in req["headers"]
    b = req["body"]
    assert b["model"] == "MAI-Code-2-Flash" and b["reasoning_effort"] == "high" and b["max_completion_tokens"] > 0
    assert "max_tokens" not in b


def test_mai_thinking_sends_no_effort():
    seen, handler = recorder()
    stream(mai(handler), info("mai", "MAI-Thinking-1"), [ChatMessage("user", "Hỏi")], "high")
    assert "reasoning_effort" not in seen[-1]["body"]


def test_mai_missing_endpoint_has_clear_message():
    p = MAIProvider(KEYS["mai"], timeout=5)
    err = only_error(stream(p, info("mai", "MAI-Code-2"), [ChatMessage("user", "Hỏi")]))
    assert err.error.code == "missing_endpoint" and "endpoint" in err.text
    err = only_error(stream(MAIProvider("", timeout=5, base_url=ENDPOINT), info("mai", "MAI-Code-2"),
                            [ChatMessage("user", "Hỏi")]))
    assert err.error.code == "missing_key"


@pytest.mark.parametrize("status, payload, code", [
    (401, {"error": {"code": "401", "message": "Access denied due to invalid subscription key."}}, "auth"),
    (404, {"error": {"code": "DeploymentNotFound", "message": "The API deployment for this resource does not exist."}},
     "model_not_found"),
    (429, {"error": {"code": "429", "message": "Rate limit is exceeded."}}, "rate_limit"),
])
def test_mai_errors(status, payload, code):
    _seen, handler = recorder(status=status, json_body=payload)
    err = only_error(stream(mai(handler), info("mai", "MAI-Code-2"), [ChatMessage("user", "Hỏi")]))
    assert err.error.code == code and KEYS["mai"] not in err.text


def test_mai_safety_block_mid_stream():
    body = sse_body([(None, {"choices": [{"index": 0, "delta": {"content": "Một phần"}, "finish_reason": None}]}),
                     (None, {"error": {"type": "SafetyBlockedError", "message": "Output blocked"}}),
                     (None, "[DONE]")])
    _seen, handler = recorder(body)
    events = stream(mai(handler), info("mai", "MAI-Code-2"), [ChatMessage("user", "Hỏi")])
    assert only_error(events).error.code == "refused"


# ------------------------------------------------------------------ trang Cài đặt: endpoint


@pytest.fixture()
def reg():
    from app.config import settings

    registry = ModelRegistry(build_providers({}), settings.models_file)
    app.dependency_overrides[get_registry] = lambda: registry
    yield registry
    app.dependency_overrides.pop(get_registry, None)
    for name in ("MAI_API_KEY", "MAI_BASE_URL", "COMMANDCODE_API_KEY"):
        os.environ.pop(name, None)


def test_settings_endpoint_flow(client, reg):
    by = {p["id"]: p for p in client.get("/api/settings/ai").json()["providers"]}
    assert by["mai"]["needs_endpoint"] and by["mai"]["endpoint"] is None and not by["commandcode"]["needs_endpoint"]
    assert by["commandcode"]["key_url"].startswith("https://commandcode.ai") and "Go" in by["commandcode"]["note"]

    # Key trước: lưu được nhưng chưa dùng được (thiếu endpoint), không tốn token kiểm tra.
    r = client.put("/api/settings/ai/mai/key", json={"key": KEYS["mai"]}).json()
    assert r["ok"] and not r["verified"] and "endpoint" in r["message"] and not r["provider"]["available"]

    r = client.put("/api/settings/ai/mai/endpoint", json={"endpoint": "http://khong-an-toan.example"})
    assert r.status_code == 422
    r = client.put("/api/settings/ai/mai/endpoint", json={"endpoint": ENDPOINT + "/mai/v1/"}).json()
    assert r["ok"] and r["provider"]["available"] and r["provider"]["endpoint"] == ENDPOINT
    assert f"MAI_BASE_URL={ENDPOINT}\n" in ENV_FILE.read_text(encoding="utf-8")
    assert reg.providers["mai"].base_url == ENDPOINT + "/mai/v1"
    ids = [m["id"] for m in client.get("/api/models").json()["models"]]
    assert "mai:MAI-Code-2-Flash" in ids

    r = client.put("/api/settings/ai/mai/endpoint", json={"endpoint": ""}).json()
    assert r["ok"] and r["provider"]["endpoint"] is None and not r["provider"]["available"]
    assert client.put("/api/settings/ai/openai/endpoint", json={"endpoint": ENDPOINT}).status_code == 404

    # Command Code: không có API kiểm tra key -> lưu, báo "chưa kiểm tra" (không báo nhầm là mất mạng).
    r = client.put("/api/settings/ai/commandcode/key", json={"key": KEYS["commandcode"]}).json()
    assert r["ok"] and not r["verified"] and "chưa kiểm tra" in r["message"] and "mất mạng" not in r["message"]
    client.delete("/api/settings/ai/commandcode/key")
    client.delete("/api/settings/ai/mai/key")
