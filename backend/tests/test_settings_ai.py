"""Trang Cài đặt → AI & API key: lưu key trên web (ghi .env tạm của test), kiểm tra key không tốn
token, model đại diện mỗi hãng, model tuỳ chỉnh (kiểm tra đúng tên), provider xAI và OpenRouter."""

from __future__ import annotations

import asyncio
import json
import os

import httpx
import pytest

from app.config import ENV_FILE
from app.main import app
from app.providers.base import ChatMessage, StreamEvent
from app.providers.model_info import ModelInfo
from app.providers.openai_compat import OpenRouterProvider, XAIProvider
from app.providers.pricing import usage_cost
from app.providers.reasoning import map_reasoning
from app.providers.registry import MAX_MODELS_PER_PROVIDER, ModelRegistry, build_providers, get_registry
from app.services import ai_config, keystore


def sse(chunks: list[dict | str], *, comments: bool = False) -> bytes:
    out = []
    if comments:
        out += [": OPENROUTER PROCESSING", ""]
    for c in chunks:
        out += ["data: " + (c if isinstance(c, str) else json.dumps(c)), ""]
    return ("\n".join(out) + "\n").encode()


def model(pid: str, name: str, levels=("off", "low", "medium", "high"), **kw) -> ModelInfo:
    return ModelInfo(id=f"{pid}:{name}", provider=pid, model=name, label=name, supports_reasoning=bool(levels),
                     reasoning_levels=tuple(levels), default_reasoning=levels[0] if levels else None, **kw)


def run(provider, m, level="high"):
    async def go():
        return [e async for e in provider.stream_chat([ChatMessage("user", "Hỏi")], "Hệ thống", m, level)]
    return asyncio.run(go())


# ------------------------------------------------------------------ keystore (.env)


def test_keystore_writes_only_its_line_and_keeps_rest(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# chú thích tiếng Việt\nGEMINI_API_KEY=\nPORT=8000\nGEMINI_API_KEY=dup\n", encoding="utf-8")
    monkeypatch.setattr(keystore, "ENV_FILE", env)
    monkeypatch.setattr(keystore, "SYSTEM_ENV_NAMES", frozenset())
    # keystore.write cũng đổi os.environ. Khôi phục cả hai biến khi kết thúc test.
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("XAI_API_KEY", "")
    keystore.write("GEMINI_API_KEY", "AIzaTEST1234567890")
    keystore.write("XAI_API_KEY", "xai-abcdef123456")
    text = env.read_text(encoding="utf-8")
    assert text == ("# chú thích tiếng Việt\nGEMINI_API_KEY=AIzaTEST1234567890\nPORT=8000\n\n"
                    "XAI_API_KEY=xai-abcdef123456\n")
    assert os.environ["XAI_API_KEY"] == "xai-abcdef123456"
    keystore.write("XAI_API_KEY", None)
    assert "XAI_API_KEY=\n" in env.read_text(encoding="utf-8") and "XAI_API_KEY" not in os.environ
    assert not list(tmp_path.glob(".env.*.tmp"))  # không để lại file tạm


@pytest.mark.parametrize("bad", ["", "   ", "short", "abc def ghi jkl", "key\nINJECT=1", 'sk-"quoted"-123', "x" * 600])
def test_keystore_rejects_bad_keys(bad):
    with pytest.raises(keystore.KeyError_):
        keystore.validate(bad)


def test_keystore_refuses_system_env(monkeypatch, tmp_path):
    monkeypatch.setattr(keystore, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(keystore, "SYSTEM_ENV_NAMES", frozenset({"OPENAI_API_KEY"}))
    with pytest.raises(keystore.KeyError_, match="cài đặt của Windows"):
        keystore.write("OPENAI_API_KEY", "sk-proj-123456789")
    assert keystore.hint("sk-proj-ABCDWXYZ") == "…WXYZ" and keystore.hint("short") is None


# ------------------------------------------------------------------ API /settings/ai


@pytest.fixture()
def reg(tmp_path):
    """Registry riêng cho test, có cấu hình người dùng thật (database tạm) + models.json nhỏ."""
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "xai", "model": "grok-a", "label": "Grok A", "reasoning_levels": ["low", "high"]},
        {"provider": "xai", "model": "grok-b", "label": "Grok B", "cheap": True},
        {"provider": "openrouter", "model": "openai/x", "label": "X qua OpenRouter"},
        {"provider": "gemini", "model": "gem-1"},
    ]}), encoding="utf-8")
    registry = ModelRegistry(build_providers({}), models, ai_config.DbConfigStore())
    app.dependency_overrides[get_registry] = lambda: registry
    yield registry
    app.dependency_overrides.pop(get_registry, None)
    for pid in ("xai", "openrouter"):
        ai_config.set_selected(pid, None)
        for m in [m for m in registry.provider_models(pid) if m.custom]:
            ai_config.remove_custom(pid, m.model)
    for name in ("XAI_API_KEY", "OPENROUTER_API_KEY"):
        os.environ[name] = ""


def mock(registry, pid, handler):
    registry.providers[pid].transport = httpx.MockTransport(handler)


def test_settings_lists_providers_without_leaking_keys(client, reg):
    reg.providers["xai"].api_key = "xai-TOPSECRETKEY9999"
    body = client.get("/api/settings/ai").json()
    assert "TOPSECRET" not in json.dumps(body)
    by = {p["id"]: p for p in body["providers"]}
    assert set(by) == {"gemini", "openai", "anthropic", "deepseek", "xai", "openrouter", "groq", "kimi", "qwen", "zai", "minimax", "meta",
                       "commandcode", "mai", "perplexity", "mistral",
                       "cohere", "cerebras", "nvidia", "together"}
    for pid in ("cohere", "cerebras", "nvidia", "together"):
        assert by[pid]["key_env"] == pid.upper() + "_API_KEY" and by[pid]["key_url"].startswith("https://")
    assert by["xai"]["has_key"] and by["xai"]["key_hint"] == "…9999" and by["xai"]["available"]
    assert by["xai"]["selected_model"] == "xai:grok-a"  # model đầu tiên = đại diện mặc định
    assert [m["id"] for m in by["xai"]["models"]] == ["xai:grok-a", "xai:grok-b"]
    assert by["openrouter"]["key_env"] == "OPENROUTER_API_KEY" and not by["openrouter"]["has_key"]
    assert by["xai"]["key_url"].startswith("https://")


def test_save_key_verifies_then_writes_env_and_applies_without_restart(client, reg):
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.url.path, req.headers.get("authorization")))
        if req.headers.get("authorization") == "Bearer xai-GOODKEY12345":
            return httpx.Response(200, json={"api_key_blocked": False, "api_key_disabled": False, "team_blocked": False})
        # xAI trả 400 (không phải 401) khi key sai.
        return httpx.Response(400, json={"code": "invalid-argument", "error": "Incorrect API key provided."})

    mock(reg, "xai", handler)
    r = client.put("/api/settings/ai/xai/key", json={"key": "xai-BADKEY000000"})
    assert r.status_code == 200 and r.json()["ok"] is False and "từ chối" in r.json()["message"]
    assert "XAI_API_KEY=xai-BAD" not in (ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else "")
    assert client.get("/api/models").json()["models"] == []  # chưa có key -> chưa có model

    r = client.put("/api/settings/ai/xai/key", json={"key": "  xai-GOODKEY12345  "})
    body = r.json()
    assert body["ok"] and body["verified"] and body["provider"]["key_hint"] == "…2345"
    assert seen[-1] == ("/v1/api-key", "Bearer xai-GOODKEY12345")
    assert "XAI_API_KEY=xai-GOODKEY12345\n" in ENV_FILE.read_text(encoding="utf-8")
    assert "xai-GOODKEY12345" not in r.text.replace("…2345", "")
    # Có hiệu lực ngay: bộ chọn notebook hiện đúng 1 model đại diện của xAI.
    assert [m["id"] for m in client.get("/api/models").json()["models"]] == ["xai:grok-a"]

    r = client.delete("/api/settings/ai/xai/key")
    assert r.json()["ok"] and not r.json()["provider"]["has_key"]
    assert client.get("/api/models").json()["models"] == []


def test_blocked_xai_key_is_rejected(client, reg):
    mock(reg, "xai", lambda req: httpx.Response(200, json={"api_key_blocked": True}))
    r = client.put("/api/settings/ai/xai/key", json={"key": "xai-BLOCKED123456"})
    assert r.json()["ok"] is False


def test_key_saved_when_provider_unreachable(client, reg):
    def handler(req):
        raise httpx.ConnectError("offline")

    mock(reg, "openrouter", handler)
    r = client.put("/api/settings/ai/openrouter/key", json={"key": "sk-or-v1-OFFLINE1234"})
    body = r.json()
    assert body["ok"] and body["verified"] is False and "chưa kiểm tra được" in body["message"]


def test_openrouter_key_checked_on_key_endpoint(client, reg):
    paths = []

    def handler(req):
        paths.append(req.url.path)
        return httpx.Response(401, json={"error": {"message": "User not found.", "code": 401}})

    mock(reg, "openrouter", handler)
    r = client.put("/api/settings/ai/openrouter/key", json={"key": "sk-or-v1-WRONG12345"})
    assert r.json()["ok"] is False and paths == ["/api/v1/key"]  # /models không cần key nên không dùng


def test_key_validation_and_unknown_provider(client, reg):
    assert client.put("/api/settings/ai/xai/key", json={"key": "has space key"}).status_code == 422
    assert client.put("/api/settings/ai/khong-co/key", json={"key": "abcdefgh1234"}).status_code == 404
    assert client.put("/api/settings/ai/xai/key", json={"key": "x", "extra": 1}).status_code == 422


def test_select_representative_model(client, reg):
    reg.providers["xai"].api_key = "xai-KEY123456789"
    r = client.put("/api/settings/ai/xai/model", json={"model_id": "xai:grok-b"})
    assert r.status_code == 200 and r.json()["selected_model"] == "xai:grok-b"
    models = client.get("/api/models").json()
    assert [m["id"] for m in models["models"]] == ["xai:grok-b"]
    assert models["default_model"] == "xai:grok-b"
    # Model không phải đại diện vẫn dùng được khi gửi thẳng id (vd. tin nhắn cũ, thử lại).
    assert reg.resolve("xai:grok-a")[0].id == "xai:grok-a"
    assert client.put("/api/settings/ai/xai/model", json={"model_id": "xai:khong-co"}).status_code == 404
    assert client.put("/api/settings/ai/xai/model", json={"model_id": None}).json()["selected_model"] == "xai:grok-a"


def test_custom_model_must_exist_at_provider(client, reg):
    reg.providers["openrouter"].api_key = "sk-or-v1-KEY1234567"

    def handler(req: httpx.Request):
        if req.url.path == "/api/v1/model/anthropic/claude-new":
            return httpx.Response(200, json={"data": {
                "id": "anthropic/claude-new", "name": "Claude New", "context_length": 500000,
                "top_provider": {"max_completion_tokens": 64000},
                "supported_parameters": ["reasoning", "max_tokens"],
                "reasoning": {"mandatory": True, "supported_efforts": ["low", "medium", "high"]},
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                "pricing": {"prompt": "0.000003", "completion": "0.000015", "input_cache_read": "0.0000003"},
            }})
        return httpx.Response(404, json={"error": {"message": "Model not found", "code": 404}})

    mock(reg, "openrouter", handler)
    r = client.post("/api/settings/ai/openrouter/custom-models", json={"model": "anthropic/claude-sai-ten"})
    assert r.status_code == 404 and "không có model" in r.json()["detail"]
    assert client.post("/api/settings/ai/openrouter/custom-models", json={"model": "co dau cach"}).status_code == 422

    r = client.post("/api/settings/ai/openrouter/custom-models", json={"model": "anthropic/claude-new"})
    assert r.status_code == 201, r.text
    p = r.json()
    # Model vừa thêm được tick thêm (các model đang hiện trong notebook vẫn giữ).
    assert p["selected_models"] == ["openrouter:openai/x", "openrouter:anthropic/claude-new"]
    added = next(m for m in p["models"] if m["custom"])
    assert added["label"] == "Claude New" and added["context_window"] == 500000
    assert added["reasoning_levels"] == ["low", "medium", "high"]  # suy luận bắt buộc -> không có "off"
    assert added["price"] == {"input": 3.0, "output": 15.0, "cached_input": 0.3} and added["vision"]
    assert [m["id"] for m in client.get("/api/models").json()["models"]] == [
        "openrouter:openai/x", "openrouter:anthropic/claude-new"]
    # Trùng tên -> 409; xoá -> chỉ còn model đầu tiên.
    assert client.post("/api/settings/ai/openrouter/custom-models",
                       json={"model": "anthropic/claude-new"}).status_code == 409
    r = client.delete("/api/settings/ai/openrouter/custom-models/anthropic/claude-new")
    assert r.status_code == 200 and r.json()["selected_models"] == ["openrouter:openai/x"]
    assert client.delete("/api/settings/ai/openrouter/custom-models/anthropic/claude-new").status_code == 404


def test_custom_model_without_key_is_saved_unchecked_and_has_limit(client, reg, monkeypatch):
    # Chưa có key: vẫn thêm được (chưa hỏi được hãng nên lưu đúng tên đã gõ, đánh dấu "chưa kiểm tra").
    r = client.post("/api/settings/ai/xai/custom-models", json={"model": "grok-x", "select": False})
    assert r.status_code == 201, r.text
    added = next(m for m in r.json()["models"] if m["model"] == "grok-x")
    assert added["custom"] and added["unchecked"] and added["reasoning_levels"] == ["low", "medium", "high"]
    assert client.delete("/api/settings/ai/xai/custom-models/grok-x").status_code == 200
    reg.providers["xai"].api_key = "xai-KEY123456789"
    mock(reg, "xai", lambda req: httpx.Response(200, json={"data": [
        {"id": f"grok-{i}", "aliases": [f"grok-alias-{i}"]} for i in range(12)]}))
    monkeypatch.setattr(ai_config, "MAX_CUSTOM_PER_PROVIDER", 2)
    assert client.post("/api/settings/ai/xai/custom-models", json={"model": "grok-alias-1", "select": False}).status_code == 201
    assert client.post("/api/settings/ai/xai/custom-models", json={"model": "grok-2", "select": False}).status_code == 201
    r = client.post("/api/settings/ai/xai/custom-models", json={"model": "grok-3"})
    assert r.status_code == 409 and "tối đa" in r.json()["detail"]


def test_model_test_endpoint(client, reg):
    reg.providers["xai"].api_key = "xai-KEY123456789"
    mock(reg, "xai", lambda req: httpx.Response(200, content=sse([
        {"choices": [{"delta": {"content": "OK"}}]},
        {"choices": [], "usage": {"prompt_tokens": 20, "completion_tokens": 1, "cost_in_usd_ticks": 50000}},
        "[DONE]"]), headers={"content-type": "text/event-stream"}))
    r = client.post("/api/settings/ai/xai/test", json={"model_id": "xai:grok-b"}).json()
    assert r["ok"] and r["reply"] == "OK" and r["usage"]["cost_usd"] == pytest.approx(0.000005)

    mock(reg, "xai", lambda req: httpx.Response(404, json={"code": "not-found", "error": "Model not found"}))
    r = client.post("/api/settings/ai/xai/test", json={}).json()
    assert r["ok"] is False and "không tồn tại" in r["message"]


def test_registry_limits_twenty_models_per_provider(tmp_path):
    f = tmp_path / "models.json"
    f.write_text(json.dumps({"models": [{"provider": "openai", "model": f"m{i}"} for i in range(22)]}), encoding="utf-8")
    reg = ModelRegistry(build_providers({}), f)
    assert len(reg.all_models()) == 20 and len(reg.errors) == 2 and "tối đa 20" in reg.errors[0]


def test_bundled_catalog_is_current():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    by = {}
    for m in reg.all_models():
        by.setdefault(m.provider, []).append(m)
    assert all(len(v) <= MAX_MODELS_PER_PROVIDER for v in by.values())
    first = {p: v[0].model for p, v in by.items()}
    assert first["gemini"] == "gemini-helium" and first["openai"] == "gpt-6.3-astra"
    assert first["xai"] == "grok-4.7" and first["openrouter"].count("/") == 1
    assert first["anthropic"] == "claude-fable-5-2"


# ------------------------------------------------------------------ provider xAI & OpenRouter


def test_xai_stream_reasoning_usage_and_cost():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content=sse([
            {"choices": [{"delta": {"reasoning_content": "Nghĩ..."}}]},
            {"choices": [{"delta": {"content": "Trả lời"}, "finish_reason": "stop"}]},
            # Chunk usage của xAI có choices = []; completion_tokens KHÔNG gồm token suy luận.
            {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10,
                                      "completion_tokens_details": {"reasoning_tokens": 30},
                                      "prompt_tokens_details": {"cached_tokens": 40},
                                      "cost_in_usd_ticks": 1_234_000}},
            "[DONE]"]))

    p = XAIProvider("xai-KEY123456789", timeout=5)
    p.transport = httpx.MockTransport(handler)
    m = model("xai", "grok-4.3", price=None)
    events = run(p, m, "off")
    assert seen["url"] == "https://api.x.ai/v1/chat/completions"
    assert seen["body"]["reasoning_effort"] == "none" and seen["body"]["max_completion_tokens"] > 0
    assert [e.type for e in events] == ["thinking", "token", "usage"]
    u = events[-1].usage
    assert u.output_tokens == 40 and u.thinking_tokens == 30 and u.cached_input_tokens == 40
    assert u.cost_usd == pytest.approx(0.0001234)
    assert usage_cost(None, u.as_dict()) == pytest.approx(0.0001234)  # chi phí thật được ưu tiên


def test_xai_no_reasoning_param_for_non_reasoning_model():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, content=sse([{"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}]}, "[DONE]"]))

    p = XAIProvider("xai-KEY123456789", timeout=5)
    p.transport = httpx.MockTransport(handler)
    run(p, model("xai", "grok-4.20-0309-non-reasoning", levels=()), "high")
    assert "reasoning_effort" not in bodies[0]


def test_xai_flat_error_body():
    p = XAIProvider("xai-KEY123456789", timeout=5)
    p.transport = httpx.MockTransport(lambda req: httpx.Response(
        400, json={"code": "invalid-argument", "error": "Incorrect API key provided."}))
    events = run(p, model("xai", "grok-4.7", levels=("low", "high")))
    assert events[-1].type == "error" and events[-1].error.code == "auth"
    assert "xai-KEY123456789" not in events[-1].text


def test_openrouter_stream_comments_reasoning_cost_and_midstream_error():
    seen = {}

    def ok(req: httpx.Request):
        seen["body"] = json.loads(req.content)
        seen["headers"] = req.headers
        return httpx.Response(200, content=sse([
            {"choices": [{"delta": {"reasoning": "Suy nghĩ"}}]},
            {"choices": [{"delta": {"content": "Kết quả"}, "finish_reason": "stop"}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 50, "completion_tokens": 20, "cost": 0.0042,
                       "completion_tokens_details": {"reasoning_tokens": 5}}},
            "[DONE]"], comments=True))

    p = OpenRouterProvider("sk-or-v1-KEY1234567", timeout=5)
    p.transport = httpx.MockTransport(ok)
    events = run(p, model("openrouter", "openai/gpt-6.1-terra"), "medium")
    assert seen["body"]["reasoning"] == {"effort": "medium"} and seen["body"]["max_tokens"] > 0
    assert "stream_options" not in seen["body"] and seen["headers"]["x-openrouter-title"] == "ResearchBook"
    assert [e.type for e in events] == ["thinking", "token", "usage"]
    assert events[-1].usage.cost_usd == pytest.approx(0.0042) and events[-1].usage.output_tokens == 20

    assert map_reasoning("openrouter", model("openrouter", "a/b"), "off").params == {"reasoning": {"effort": "none"}}

    p.transport = httpx.MockTransport(lambda req: httpx.Response(200, content=sse([
        {"choices": [{"delta": {"content": "Đang"}}]},
        {"error": {"code": 502, "message": "Provider down"}, "choices": [{"delta": {}, "finish_reason": "error"}]},
    ])))
    events = run(p, model("openrouter", "openai/gpt-6.1-terra"), "medium")
    assert events[-1].type == "error" and events[-1].error.code in ("overloaded", "interrupted")


def test_openrouter_402_and_403():
    for status, code in ((402, "quota"), (403, "refused")):
        p = OpenRouterProvider("sk-or-v1-KEY1234567", timeout=5)
        p.transport = httpx.MockTransport(lambda req, s=status: httpx.Response(
            s, json={"error": {"code": s, "message": "x", "metadata": {}}}))
        events = run(p, model("openrouter", "a/b"))
        assert events[-1].error.code == code


def test_studio_event_usage_keeps_reported_cost():
    from app.studio.service import _Usage

    u = _Usage()
    for cost in (0.001, 0.002):
        ev = StreamEvent.make_usage(__import__("app.providers.base", fromlist=["Usage"]).Usage(
            input_tokens=10, output_tokens=5, cost_usd=cost))
        u.add(ev)
    assert u.data["cost_usd"] == pytest.approx(0.003)


# ------------------------------------------------------------------ bật / tắt tạm nhà cung cấp

def test_toggle_provider_off_keeps_key_hides_models_and_blocks_calls(client, reg):
    """Gạt TẮT tạm: key giữ nguyên, model ẩn khỏi notebook, mọi lời gọi bị chặn; bật lại là dùng tiếp."""
    from app.providers.registry import ModelError

    reg.providers["xai"].api_key = "xai-KEY123456789"
    reg.providers["openrouter"].api_key = "sk-or-KEY123456789"
    try:
        picker = [m["provider"] for m in client.get("/api/models").json()["models"]]
        assert "xai" in picker and "openrouter" in picker

        r = client.put("/api/settings/ai/xai/enabled", json={"enabled": False})
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["enabled"] is False and p["has_key"] and p["key_hint"] == "…6789"  # key vẫn còn
        assert reg.providers["xai"].api_key == "xai-KEY123456789"
        # Ẩn khỏi bộ chọn model của notebook, hãng khác không ảnh hưởng.
        body = client.get("/api/models").json()
        assert [m["provider"] for m in body["models"]] == ["openrouter"]
        assert reg.default_model().provider == "openrouter"
        # Gọi thẳng model của hãng đang tắt -> báo rõ, không gọi API.
        with pytest.raises(ModelError) as ei:
            reg.resolve("xai:grok-a")
        assert ei.value.code == "provider_disabled" and "tạm tắt" in ei.value.message
        nid = client.post("/api/notebooks", json={"title": "T"}).json()["id"]
        r = client.post(f"/api/notebooks/{nid}/chat", json={"question": "?", "model": "xai:grok-a"})
        assert r.status_code == 409 and "tạm tắt" in r.json()["detail"]
        # Trang Cài đặt vẫn liệt kê hãng (để bật lại), trạng thái lưu trong database.
        by = {x["id"]: x for x in client.get("/api/settings/ai").json()["providers"]}
        assert by["xai"]["enabled"] is False and by["openrouter"]["enabled"] is True
        assert "xai" in ai_config.load_disabled()

        r = client.put("/api/settings/ai/xai/enabled", json={"enabled": True})
        assert r.json()["enabled"] is True
        assert "xai" in [m["provider"] for m in client.get("/api/models").json()["models"]]
        assert reg.resolve("xai:grok-a")[0].id == "xai:grok-a"
        client.delete(f"/api/notebooks/{nid}")
        # Dữ liệu sai / hãng không có.
        assert client.put("/api/settings/ai/xai/enabled", json={"enabled": "hmm"}).status_code == 422
        assert client.put("/api/settings/ai/xai/enabled", json={}).status_code == 422
        assert client.put("/api/settings/ai/xai/enabled", json={"enabled": False, "x": 1}).status_code == 422
        assert client.put("/api/settings/ai/khong-co/enabled", json={"enabled": False}).status_code == 404
    finally:
        ai_config.set_enabled("xai", True)


def test_disabled_provider_not_used_for_embedding(monkeypatch):
    from app.retrieval import embedding, local_embed

    monkeypatch.setattr(embedding.settings, "embedding_provider", "auto")
    monkeypatch.setattr(local_embed, "_packages", False)  # máy chưa cài model chạy tại chỗ -> dùng API
    env = {"GEMINI_API_KEY": "AIzaFAKEFAKEFAKEFAKEFAKE", "OPENAI_API_KEY": "sk-proj-FAKE123456"}
    try:
        assert embedding.get_embedder(env).provider == "gemini"
        ai_config.set_enabled("gemini", False)
        assert embedding.get_embedder(env).provider == "openai"  # Gemini tắt -> dùng OpenAI
        ai_config.set_enabled("openai", False)
        assert embedding.get_embedder(env) is None
    finally:
        ai_config.set_enabled("gemini", True)
        ai_config.set_enabled("openai", True)


def test_pick_several_models_per_provider(client, reg):
    """Tick nhiều model của một hãng: tất cả hiện trong bộ chọn model của notebook (theo thứ tự danh mục)."""
    reg.providers["xai"].api_key = "xai-KEY123456789"
    st = client.get("/api/settings/ai").json()
    by = {p["id"]: p for p in st["providers"]}
    assert by["xai"]["selected_models"] == ["xai:grok-a"]  # chưa chọn gì: model đầu tiên
    r = client.put("/api/settings/ai/xai/picked", json={"model_id": "xai:grok-b", "picked": True})
    assert r.status_code == 200 and r.json()["selected_models"] == ["xai:grok-a", "xai:grok-b"]
    assert r.json()["selected_model"] == "xai:grok-a"  # đại diện = model đầu tiên đã tick
    picker = [m["id"] for m in client.get("/api/models").json()["models"] if m["provider"] == "xai"]
    assert picker == ["xai:grok-a", "xai:grok-b"]
    # Bỏ tick model đầu: chỉ còn grok-b (và nó thành đại diện).
    r = client.put("/api/settings/ai/xai/picked", json={"model_id": "xai:grok-a", "picked": False})
    assert r.json()["selected_models"] == ["xai:grok-b"] and r.json()["selected_model"] == "xai:grok-b"
    # Không bỏ được model cuối cùng; model không có -> 404.
    r = client.put("/api/settings/ai/xai/picked", json={"model_id": "xai:grok-b", "picked": False})
    assert r.status_code == 409 and "ít nhất một model" in r.json()["detail"]
    assert client.put("/api/settings/ai/xai/picked", json={"model_id": "xai:khong-co", "picked": True}).status_code == 404
    # Xoá (ẩn) một model đã tick: nó rời khỏi danh sách.
    client.put("/api/settings/ai/xai/picked", json={"model_id": "xai:grok-a", "picked": True})
    ai_config.set_hidden("xai:grok-a", True)
    try:
        assert client.get("/api/settings/ai").json()["providers"][0]["id"]  # vẫn đọc được
        by = {p["id"]: p for p in client.get("/api/settings/ai").json()["providers"]}
        assert by["xai"]["selected_models"] == ["xai:grok-b"]
    finally:
        ai_config.set_hidden("xai:grok-a", False)


def test_old_single_model_setting_still_works(reg):
    """Bản cũ lưu một chuỗi cho mỗi hãng: vẫn đọc được như danh sách một model."""
    from app.db import connect

    conn = connect()
    try:
        with conn:
            ai_config._set(conn, ai_config.SELECTED, {"xai": "xai:grok-b"})
    finally:
        conn.close()
    ai_config._bump()
    assert [m.id for m in reg.picked("xai")] == ["xai:grok-b"]
    assert ai_config.load()[0]["xai"] == ["xai:grok-b"]
