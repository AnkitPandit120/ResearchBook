"""Nhà cung cấp mới ở v1.1: Moonshot AI (Kimi), Alibaba Cloud (Qwen), Z.ai (GLM), MiniMax, Meta (Muse).

Tất cả chạy với máy chủ giả (httpx.MockTransport) - KHÔNG gọi API thật.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from test_providers import KEYS, collect, info, make, only_error, sse_body, text_of

from app.providers.errors import redact
from app.providers.openai_compat import KimiProvider, MetaProvider, MiniMaxProvider, QwenProvider, ZaiProvider
from app.providers.reasoning import map_reasoning, validate_native
from app.providers.registry import PROVIDER_CLASSES, ModelRegistry, build_providers

KEYS.update({"kimi": "sk-kimiSECRETSECRET12345", "qwen": "sk-qwenSECRETSECRET12345",
             "zai": "zaiSECRET0123456789.abcdefSECRET", "minimax": "eyJhbGciSECRETSECRET.minimax",
             "meta": "LLM_1234567890_SECRETSECRETSECRET"})

NEW = {
    "kimi": (KimiProvider, "MOONSHOT_API_KEY", "https://api.moonshot.ai/v1/chat/completions"),
    "qwen": (QwenProvider, "DASHSCOPE_API_KEY", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"),
    "zai": (ZaiProvider, "ZAI_API_KEY", "https://api.z.ai/api/paas/v4/chat/completions"),
    "minimax": (MiniMaxProvider, "MINIMAX_API_KEY", "https://api.minimax.io/v1/chat/completions"),
    "meta": (MetaProvider, "META_API_KEY", "https://api.meta.ai/v1/chat/completions"),
}


def chunks(*deltas, usage=None, finish="stop", usage_in_choice=False):
    events = [(None, {"choices": [{"index": 0, "delta": d, "finish_reason": None}]}) for d in deltas]
    last = {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}
    if usage is not None and usage_in_choice:
        last["choices"][0]["usage"] = usage
    events.append((None, last))
    if usage is not None and not usage_in_choice:
        events.append((None, {"choices": [], "usage": usage}))
    events.append((None, "[DONE]"))
    return sse_body(events)


def recorder(body_bytes=None, status=200, json_body=None):
    seen: dict = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content) if request.content else None
        if json_body is not None:
            return httpx.Response(status, json=json_body)
        return httpx.Response(status, content=body_bytes or chunks({"content": "OK"}, usage={"prompt_tokens": 5,
                                                                                         "completion_tokens": 1}))
    return seen, handler


def run_model(cls, model, level, handler):
    p = make(cls, handler)

    async def go():
        return [e async for e in p.stream_chat([], "Hệ thống", model, level)]
    return asyncio.run(go())


# ------------------------------------------------------------------ đăng ký

def test_registered_with_key_env_and_base_url():
    for pid, (cls, env, _url) in NEW.items():
        assert PROVIDER_CLASSES[pid] is cls and cls.id == pid and cls.key_env == env
    providers = build_providers({"MOONSHOT_API_KEY": "sk-1", "QWEN_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1"})
    assert providers["kimi"].available and not providers["qwen"].available
    # Đổi vùng bằng <ID>_BASE_URL (vd. Qwen Bắc Kinh, Z.ai / MiniMax / Kimi bản Trung Quốc).
    assert providers["qwen"].base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"


def test_bundled_models_for_new_providers():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    by: dict[str, list] = {}
    for m in reg.all_models():
        by.setdefault(m.provider, []).append(m)
    assert reg.errors == []
    first = {p: by[p][0].model for p in NEW}
    assert first == {"kimi": "kimi-k3.1-pro", "qwen": "qwen3.7-plus", "zai": "glm-5.3",
                     "minimax": "MiniMax-M3.1-Flash", "meta": "muse-spark-1.3"}
    for pid in NEW:
        assert any(m.cheap for m in by[pid]) or pid == "kimi", pid  # Kimi không có model rẻ
        for m in by[pid]:
            assert m.price is not None and m.streaming and m.supports_reasoning, m.id
            for lv in m.reasoning_levels:  # giá trị gửi cho hãng đều hợp lệ
                native = map_reasoning(pid, m, lv).native
                assert validate_native(pid, native) is None, (m.id, lv, native)
    # Hãng không tắt được suy luận thì không có mức "Tức thì".
    no_off = {"kimi:kimi-k3.1-pro", "zai:glm-5.3", "zai:glm-5.3-flash", "minimax:MiniMax-M3.1-Flash", "meta:muse-spark-1.3"}
    models = {m.id: m for m in reg.all_models()}
    assert all("off" not in models[i].reasoning_levels for i in no_off)
    assert "off" in models["zai:glm-5.2"].reasoning_levels and "off" in models["qwen:qwen3.8-flash"].reasoning_levels


# ------------------------------------------------------------------ request + luồng trả lời

@pytest.mark.parametrize("pid", list(NEW))
def test_stream_request_and_reasoning_text(pid):
    cls, _env, url = NEW[pid]
    reasoning_delta = {"reasoning_content": "Nghĩ"}
    body = chunks(reasoning_delta, {"content": "Năm 938 "}, {"content": "[1]."},
                  usage={"prompt_tokens": 100, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 60},
                         "completion_tokens_details": {"reasoning_tokens": 8}})
    seen, handler = recorder(body)
    m = info(pid, "m-1", reasoning=True, levels=("low", "medium", "high"))
    events = run_model(cls, m, "medium", handler)
    assert seen["url"] == url and seen["auth"] == f"Bearer {KEYS[pid]}"
    assert text_of(events) == "Năm 938 [1]."
    thinking = [e.text for e in events if e.type == "thinking"]
    # Meta không trả nội dung suy luận qua Chat Completions -> không đọc trường đó.
    assert thinking == ([] if pid == "meta" else ["Nghĩ"])
    usage = events[-1].usage
    assert usage.input_tokens == 100 and usage.output_tokens == 20 and usage.cached_input_tokens == 60
    b = seen["body"]
    assert b["stream"] is True and b["messages"][0] == {"role": "system", "content": "Hệ thống"}
    if pid == "zai":
        assert b["max_tokens"] > 0 and "stream_options" not in b and "max_completion_tokens" not in b
    else:
        assert b["max_completion_tokens"] > 0 and b["stream_options"] == {"include_usage": True}
    # Không gửi tham số mà các hãng này cố định / từ chối.
    for bad in ("temperature", "top_p", "n", "stop", "presence_penalty", "frequency_penalty"):
        assert bad not in b
    if pid == "minimax":
        assert b["reasoning_split"] is True


def test_kimi_usage_inside_choice_is_read():
    body = chunks({"content": "Hi"}, usage={"prompt_tokens": 7, "completion_tokens": 3}, usage_in_choice=True)
    _seen, handler = recorder(body)
    events = run_model(KimiProvider, info("kimi", "kimi-k3"), None, handler)
    assert events[-1].usage.input_tokens == 7 and events[-1].usage.output_tokens == 3


@pytest.mark.parametrize("pid,model,levels,level,expected,forbidden", [
    # Kimi K3: luôn suy luận, chỉ reasoning_effort (KHÔNG gửi "thinking").
    ("kimi", "kimi-k3.1-pro", ("low", "medium", "high"), "high", {"reasoning_effort": "max"}, ("thinking",)),
    ("kimi", "kimi-k3.1-pro", ("low", "medium", "high"), "off", {"reasoning_effort": "low"}, ("thinking",)),
    # Qwen: reasoning_effort, "none" tắt; qwen3.7 dùng enable_thinking.
    ("qwen", "qwen3.8-flash", ("off", "low", "medium", "high"), "off", {"reasoning_effort": "none"}, ("enable_thinking",)),
    ("qwen", "qwen3.8-flash", ("off", "low", "medium", "high"), "high", {"reasoning_effort": "xhigh"}, ()),
    ("zai", "glm-5.3", ("low", "medium", "high"), "medium",
     {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}, ()),
    ("zai", "glm-5.2", ("off", "low", "medium", "high"), "off", {"thinking": {"type": "disabled"}}, ("reasoning_effort",)),
    ("minimax", "MiniMax-M3.1-Flash", ("low", "medium", "high"), "high", {"reasoning_effort": "high"}, ("thinking",)),
    ("meta", "muse-spark-1.3", ("low", "medium", "high"), "low", {"reasoning_effort": "low"}, ("thinking",)),
])
def test_reasoning_params(pid, model, levels, level, expected, forbidden):
    seen, handler = recorder()
    m = info(pid, model, reasoning=True, levels=levels)
    run_model(NEW[pid][0], m, level, handler)
    for k, v in expected.items():
        assert seen["body"][k] == v, (k, seen["body"])
    for k in forbidden:
        assert k not in seen["body"]


def test_qwen37_and_minimax_m3_use_model_specific_switches():
    seen, handler = recorder()
    m = info("qwen", "qwen3.7-plus", reasoning=True, levels=("off", "low", "high"),
             reasoning_map={"off": "disabled", "low": "enabled", "high": "enabled"})
    run_model(QwenProvider, m, "off", handler)
    assert seen["body"]["enable_thinking"] is False and "reasoning_effort" not in seen["body"]
    run_model(QwenProvider, m, "high", handler)
    assert seen["body"]["enable_thinking"] is True

    m3 = info("minimax", "MiniMax-M3", reasoning=True, levels=("off", "medium"),
              reasoning_map={"off": "disabled", "medium": "adaptive"})
    run_model(MiniMaxProvider, m3, "off", handler)
    assert seen["body"]["thinking"] == {"type": "disabled"} and "reasoning_effort" not in seen["body"]
    run_model(MiniMaxProvider, m3, "high", handler)
    assert seen["body"]["thinking"] == {"type": "adaptive"} and "reasoning_effort" not in seen["body"]


def test_images_only_sent_to_vision_models():
    from app.providers.base import Attachment, ChatMessage

    msgs = [ChatMessage("user", "Đọc ảnh", attachments=(Attachment("image/png", b"\x89PNG"),))]
    for pid in NEW:
        for vision in (True, False):
            seen, handler = recorder()
            p = make(NEW[pid][0], handler)
            m = info(pid, "m")
            m = m.__class__(**{**m.__dict__, "vision": vision})

            async def go():
                return [e async for e in p.stream_chat(msgs, "", m, None)]
            asyncio.run(go())
            content = seen["body"]["messages"][-1]["content"]
            assert isinstance(content, list) is vision, (pid, vision, content)


# ------------------------------------------------------------------ lỗi -> thông báo tiếng Việt

@pytest.mark.parametrize("pid,status,payload,code", [
    ("kimi", 401, {"error": {"type": "invalid_authentication_error", "message": "Invalid Authentication"}}, "auth"),
    ("kimi", 429, {"error": {"type": "exceeded_current_quota_error", "message": "insufficient balance"}}, "quota"),
    ("kimi", 429, {"error": {"type": "rate_limit_reached_error", "message": "slow down"}}, "rate_limit"),
    ("kimi", 404, {"error": {"type": "resource_not_found_error", "message": "Not found the model"}}, "model_not_found"),
    ("qwen", 401, {"error": {"code": "invalid_api_key", "message": "Incorrect API key provided"}}, "auth"),
    ("qwen", 403, {"error": {"code": "Arrearage", "message": "Access denied, please make sure your account is in good standing."}}, "quota"),
    ("qwen", 429, {"error": {"code": "Throttling.RateQuota", "message": "Requests rate limit exceeded"}}, "rate_limit"),
    ("qwen", 429, {"error": {"code": "insufficient_quota", "message": "You exceeded your current quota"}}, "quota"),
    ("zai", 401, {"error": {"code": "1001", "message": "token expired or incorrect"}}, "auth"),
    ("zai", 429, {"error": {"code": "1113", "message": "余额不足"}}, "quota"),
    ("zai", 400, {"error": {"code": "1211", "message": "模型不存在"}}, "model_not_found"),
    ("zai", 400, {"error": {"code": "1261", "message": "Prompt 超长"}}, "context_too_long"),
    ("zai", 429, {"error": {"code": "1305", "message": "overloaded"}}, "overloaded"),
    ("minimax", 401, {"type": "error", "error": {"type": "authorized_error", "message": "login fail: (1004)"}}, "auth"),
    ("minimax", 200, {"base_resp": {"status_code": 1008, "status_msg": "insufficient balance"}}, "quota"),
    ("minimax", 200, {"base_resp": {"status_code": 2069, "status_msg": "model unavailable"}}, "model_not_found"),
    ("meta", 401, {"error": {"code": "invalid_api_key", "type": "authentication_error", "message": "Unauthorized"}}, "auth"),
    ("meta", 402, {"error": {"type": "billing_error", "message": "Add a payment method"}}, "quota"),
    ("meta", 429, {"error": {"type": "rate_limit_error", "message": "Too many requests"}}, "rate_limit"),
])
def test_errors_are_classified(pid, status, payload, code, monkeypatch):
    monkeypatch.setattr("app.providers.base._backoff", lambda *a: 0)
    _seen, handler = recorder(status=status, json_body=payload)
    e = only_error(collect(make(NEW[pid][0], handler), "m-1"))
    assert e.error.code == code, (pid, e.error)
    assert KEYS[pid] not in e.text and KEYS[pid] not in e.error.detail


def test_zai_finish_reason_errors_mid_stream():
    for reason, code in (("sensitive", "refused"), ("model_context_window_exceeded", "context_too_long"),
                         ("network_error", "interrupted")):
        body = chunks({"content": "Một phần"}, finish=reason)
        _seen, handler = recorder(body)
        events = collect(make(ZaiProvider, handler), "glm-5.3")
        assert events[-1].type == "error" and events[-1].error.code == code, reason


def test_minimax_error_inside_stream():
    body = sse_body([(None, {"choices": [{"index": 0, "delta": {"content": "A"}}]}),
                     (None, {"base_resp": {"status_code": 1002, "status_msg": "rate limit"}})])
    _seen, handler = recorder(body)
    events = collect(make(MiniMaxProvider, handler), "MiniMax-M3")
    assert events[-1].type == "error" and events[-1].error.code == "rate_limit"


def test_key_check_endpoints_and_redaction():
    for pid, (cls, _env, url) in NEW.items():
        p = cls(KEYS[pid], timeout=5)
        check_url, headers = p.key_check_request()
        assert check_url == url.replace("/chat/completions", "/models") and headers["Authorization"] == f"Bearer {KEYS[pid]}"
    # Key Meta (LLM_...) bị che trong log kể cả khi không biết trước key.
    assert "LLM_" not in redact("lỗi với key LLM_9988776655_abcdefSECRET")


def test_settings_show_key_page_and_region_note(client, monkeypatch):
    from app.main import app
    from app.providers.registry import get_registry

    reg = ModelRegistry(build_providers({}), __import__("app.config", fromlist=["settings"]).settings.models_file)
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        by = {p["id"]: p for p in client.get("/api/settings/ai").json()["providers"]}
    finally:
        app.dependency_overrides.pop(get_registry, None)
    assert by["kimi"]["key_url"].startswith("https://platform.kimi.ai") and "quốc tế" in by["kimi"]["note"]
    assert "Singapore" in by["qwen"]["note"] and "Coding Plan" in by["zai"]["note"]
    assert by["meta"]["label"] == "Meta (Muse)" and by["meta"]["key_env"] == "META_API_KEY"
    assert all(not by[p]["has_key"] for p in NEW)
