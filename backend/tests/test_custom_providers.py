"""Nhà cung cấp tuỳ chỉnh (Anthropic / OpenAI Compatible): thêm bằng Tên + Base URL + API key, kiểm
tra kết nối trước khi lưu, nhập model (tự chọn tối đa 10), KHÔNG có mức suy luận; nút thùng rác xoá
model (model có sẵn thì ẩn, khôi phục được). Cổng API là httpx.MockTransport - không gọi mạng thật."""

from __future__ import annotations

import json
import os

import httpx
import pytest

from app.config import ENV_FILE
from app.main import app
from app.providers.custom import KIND_LABELS, key_env_for, normalize_base_url
from app.providers.registry import ModelRegistry, build_providers, get_registry
from app.routers import settings as settings_router
from app.services import ai_config

GOOD_KEY = "sk-gw-GOODKEY123456"
REMOTE = ["gpt-4o-mini", "gpt-4o", "claude-sonnet-5-5", "gemini-4-hydrogen", "text-embedding-3-large",
          "whisper-1", "deepseek-chat", "dall-e-3", "llama-4-70b", "qwen3-max", "mistral-large", "gpt-5"]


def _sse(chunks: list) -> bytes:
    return ("".join(f"data: {c if isinstance(c, str) else json.dumps(c)}\n\n" for c in chunks)).encode()


class Gateway:
    """Cổng API giả kiểu OpenAI và Anthropic; ghi lại request để kiểm tra."""

    def __init__(self, list_models: bool = True):
        self.calls: list[httpx.Request] = []
        self.list_models = list_models

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        auth = req.headers.get("authorization", "") + req.headers.get("x-api-key", "")
        if GOOD_KEY not in auth:
            return httpx.Response(401, json={"error": {"message": "Invalid API key", "type": "authentication_error"}})
        path = req.url.path
        if path.endswith("/models"):
            if not self.list_models:
                return httpx.Response(404, json={"error": {"message": "not found"}})
            return httpx.Response(200, json={"object": "list", "data": [{"id": m} for m in REMOTE]})
        body = json.loads(req.content)
        if body["model"] not in REMOTE:
            return httpx.Response(404, json={"error": {"message": f"model {body['model']} not found",
                                                       "type": "not_found_error"}})
        if path.endswith("/chat/completions"):
            return httpx.Response(200, content=_sse([
                {"choices": [{"delta": {"content": "OK"}, "finish_reason": "stop"}]},
                {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 1, "cost": 99}},
                "[DONE]"]))
        if path.endswith("/v1/messages"):
            events = [
                ("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 5}}}),
                ("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "OK"}}),
                ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
                                   "usage": {"output_tokens": 1}}),
                ("message_stop", {"type": "message_stop"}),
            ]
            raw = "".join(f"event: {n}\ndata: {json.dumps(d)}\n\n" for n, d in events)
            return httpx.Response(200, content=raw.encode())
        return httpx.Response(404)


@pytest.fixture()
def reg(tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "openai", "model": "o-a", "label": "O A"},
        {"provider": "openai", "model": "o-b", "label": "O B"},
    ]}), encoding="utf-8")
    registry = ModelRegistry(build_providers({}), models, ai_config.DbConfigStore())
    app.dependency_overrides[get_registry] = lambda: registry
    gw = Gateway()
    settings_router._TEST_TRANSPORT["value"] = httpx.MockTransport(gw)
    yield registry, gw
    settings_router._TEST_TRANSPORT.clear()
    app.dependency_overrides.pop(get_registry, None)
    for p in ai_config.load_providers():
        ai_config.delete_provider(p["id"])
        os.environ.pop(key_env_for(p["id"]), None)
    ai_config.unhide_provider("openai")


def _use_gateway(registry, pid, gw):
    registry.all_models()
    registry.providers[pid].transport = httpx.MockTransport(gw)


def _create(client, kind="openai", **kw):
    body = {"kind": kind, "label": "Cổng ABC", "base_url": "https://gw.example.com/v1", "api_key": GOOD_KEY, **kw}
    return client.post("/api/settings/ai/custom", json=body)


def test_normalize_base_url():
    assert normalize_base_url(" https://x.io/v1/chat/completions/ ", "openai") == "https://x.io/v1"
    assert normalize_base_url("https://x.io/v1/messages", "anthropic") == "https://x.io"
    assert normalize_base_url("https://x.io/anthropic/v1", "anthropic") == "https://x.io/anthropic"
    assert set(KIND_LABELS) == {"anthropic", "openai"}


def test_test_connection_before_saving(client, reg):
    url = "/api/settings/ai/custom/test"
    r = client.post(url, json={"kind": "openai", "base_url": "https://gw.example.com/v1", "api_key": "sk-gw-BADKEY000000"})
    assert r.status_code == 200 and r.json()["ok"] is False and "từ chối" in r.json()["message"]
    r = client.post(url, json={"kind": "openai", "base_url": "https://gw.example.com/v1", "api_key": GOOD_KEY})
    body = r.json()
    assert body["ok"] and body["tested_model"] == REMOTE[0] and len(body["models"]) == len(REMOTE)
    r = client.post(url, json={"kind": "openai", "base_url": "https://gw.example.com/v1", "api_key": GOOD_KEY,
                               "test_model": "khong-co-model"})
    assert r.json()["ok"] is False and "khong-co-model" in r.json()["message"]
    assert client.post(url, json={"kind": "openai", "base_url": "ftp://x", "api_key": GOOD_KEY}).status_code == 422
    assert client.post(url, json={"kind": "gemini", "base_url": "https://x.io", "api_key": GOOD_KEY}).status_code == 422
    assert ai_config.load_providers() == []  # kiểm tra không lưu gì


def test_create_openai_compatible_provider(client, reg):
    registry, gw = reg
    r = _create(client, test_model="claude-sonnet-5-5")
    assert r.status_code == 201, r.text
    p = r.json()
    pid = p["id"]
    assert pid.startswith("custom-") and p["custom_kind"] == "openai" and p["label"] == "Cổng ABC"
    assert p["base_url"] == "https://gw.example.com/v1" and p["has_key"] and p["key_hint"] == "…3456"
    assert GOOD_KEY not in r.text.replace("…3456", "")
    # Key nằm trong .env (biến CUSTOM_<MÃ>_API_KEY), KHÔNG nằm trong database.
    assert f"{key_env_for(pid)}={GOOD_KEY}" in ENV_FILE.read_text(encoding="utf-8")
    assert all("api_key" not in item for item in ai_config.load_providers())
    # Model vừa chạy thử được thêm sẵn làm đại diện, KHÔNG có mức suy luận.
    assert p["selected_model"] == f"{pid}:claude-sonnet-5-5"
    assert p["models"][0]["reasoning_levels"] == [] and p["models"][0]["supports_reasoning"] is False
    picker = client.get("/api/models").json()["models"]
    assert [m["id"] for m in picker] == [f"{pid}:claude-sonnet-5-5"]
    assert picker[0]["provider_kind"] == "openai"  # ô chọn model hiện logo OpenAI cho cổng này

    # Gọi thật qua cổng: không gửi tham số suy luận / ảnh, gửi max_tokens.
    _use_gateway(registry, pid, gw)
    r = client.post(f"/api/settings/ai/{pid}/test", json={})
    assert r.json()["ok"] and r.json()["reply"] == "OK"
    body = json.loads(gw.calls[-1].content)
    assert gw.calls[-1].url.path == "/v1/chat/completions"
    assert "reasoning_effort" not in body and "reasoning" not in body and body["max_tokens"] > 0
    assert gw.calls[-1].headers["authorization"] == f"Bearer {GOOD_KEY}"
    # "cost" của cổng bên thứ 3 không được coi là USD.
    assert "cost_usd" not in (r.json()["usage"] or {})


def test_token_quota_blocks_only_custom_provider(client, reg):
    """Vượt hạn mức token -> nút Chạy thử / chat của Custom Provider bị chặn (402), báo tiếng Việt."""
    from app.db import connect

    registry, gw = reg
    pid = _create(client, test_model="claude-sonnet-5-5").json()["id"]
    _use_gateway(registry, pid, gw)
    conn = connect()
    with conn:
        conn.execute("DELETE FROM usage_log")
        conn.execute("DELETE FROM app_settings WHERE key = 'budget'")
    conn.close()
    try:
        assert client.post(f"/api/settings/ai/{pid}/test", json={}).json()["ok"]  # 5 + 1 token
        assert client.get("/api/budget").json()["today_tokens"] == 6
        client.put("/api/budget", json={"action": "block", "token_daily_limit": 6})
        r = client.post(f"/api/settings/ai/{pid}/test", json={})
        assert r.status_code == 402 and "token" in r.json()["detail"] and "Custom Provider" in r.json()["detail"]
        # Ô chat báo trước (context-estimate) theo đúng nhà cung cấp của model đang chọn.
        nid = client.post("/api/notebooks", json={"title": "Q"}).json()["id"]
        est = client.post(f"/api/notebooks/{nid}/context-estimate", json={"model": f"{pid}:claude-sonnet-5-5"}).json()
        assert est["budget"]["scope"] == "tokens" and est["budget"]["blocked"]
        r = client.post(f"/api/notebooks/{nid}/chat", json={"question": "?", "model": f"{pid}:claude-sonnet-5-5"})
        assert r.status_code == 402
        client.delete(f"/api/notebooks/{nid}")
    finally:
        conn = connect()
        with conn:
            conn.execute("DELETE FROM usage_log")
            conn.execute("DELETE FROM app_settings WHERE key = 'budget'")
        conn.close()


def test_create_rejects_bad_key_or_url(client, reg):
    r = _create(client, api_key="sk-gw-BADKEY000000")
    assert r.status_code == 422 and "từ chối" in r.json()["detail"]
    assert _create(client, api_key="").status_code == 422
    assert _create(client, base_url="not-a-url").status_code == 422
    assert ai_config.load_providers() == []


def test_anthropic_compatible_provider(client, reg):
    registry, gw = reg
    r = _create(client, kind="anthropic", base_url="https://proxy.example.com/v1/messages", test_model="claude-sonnet-5-5")
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["custom_kind"] == "anthropic" and r.json()["base_url"] == "https://proxy.example.com"
    assert [m["provider_kind"] for m in client.get("/api/models").json()["models"]] == ["anthropic"]
    _use_gateway(registry, pid, gw)
    assert client.post(f"/api/settings/ai/{pid}/test", json={}).json()["ok"]
    req = gw.calls[-1]
    body = json.loads(req.content)
    assert req.url.path == "/v1/messages" and req.headers["x-api-key"] == GOOD_KEY
    assert "thinking" not in body and "output_config" not in body and isinstance(body["system"], str)


def test_import_models_auto_picks_10_chat_models(client, reg):
    registry, gw = reg
    pid = _create(client).json()["id"]
    _use_gateway(registry, pid, gw)
    r = client.post(f"/api/settings/ai/{pid}/import-models", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    names = [m["model"] for m in body["provider"]["models"]]
    # Cổng có 12 model nhưng 3 model không phải chat (embedding, whisper, dall-e) bị bỏ qua.
    assert len(names) == 9 and len(body["added"]) == 8  # 1 model thử lúc tạo + 8 model nhập
    assert not any(x in " ".join(names) for x in ("embedding", "whisper", "dall-e"))
    assert all(m["reasoning_levels"] == [] for m in body["provider"]["models"])
    # Chọn tay vẫn thêm được model mà danh sách tự chọn đã bỏ qua -> đủ 10.
    r = client.post(f"/api/settings/ai/{pid}/import-models", json={"models": ["whisper-1"]})
    assert r.json()["added"] == ["whisper-1"] and len(r.json()["provider"]["models"]) == 10
    # Đã đầy 10 model -> không nhập thêm được.
    r = client.post(f"/api/settings/ai/{pid}/import-models", json={"models": ["dall-e-3"]})
    assert r.json()["added"] == [] and r.json()["skipped"] == ["dall-e-3"]


def test_import_selected_models_and_custom_model_by_test_run(client, reg):
    registry, gw = reg
    pid = _create(client).json()["id"]
    _use_gateway(registry, pid, gw)
    r = client.post(f"/api/settings/ai/{pid}/import-models", json={"models": ["gpt-4o", "khong-co"]})
    assert r.json()["added"] == ["gpt-4o"] and r.json()["skipped"] == ["khong-co"]
    # Model tuỳ chỉnh của cổng bên thứ 3: kiểm tra bằng cách chạy thử thật.
    gw.list_models = False
    r = client.post(f"/api/settings/ai/{pid}/custom-models", json={"model": "qwen3-max", "select": False})
    assert r.status_code == 201 and any(m["model"] == "qwen3-max" for m in r.json()["models"])
    r = client.post(f"/api/settings/ai/{pid}/custom-models", json={"model": "khong-ton-tai"})
    assert r.status_code == 422 and "Chạy thử" in r.json()["detail"]


def test_update_and_delete_custom_provider(client, reg):
    registry, gw = reg
    pid = _create(client).json()["id"]
    body = {"kind": "openai", "label": "Tên mới", "base_url": "https://gw.example.com/v1/", "api_key": ""}
    r = client.put(f"/api/settings/ai/custom/{pid}", json=body)  # key trống = giữ key cũ
    assert r.status_code == 200, r.text and r.json()["label"] == "Tên mới"
    assert r.json()["has_key"]
    assert client.put("/api/settings/ai/custom/custom-khongco1", json=body).status_code == 404
    r = client.delete(f"/api/settings/ai/custom/{pid}")
    assert r.status_code == 204
    assert key_env_for(pid) not in os.environ
    assert f"{key_env_for(pid)}=sk" not in ENV_FILE.read_text(encoding="utf-8")
    assert all(p["id"] != pid for p in client.get("/api/settings/ai").json()["providers"])
    assert client.get("/api/models").json()["models"] == []


def test_trash_button_hides_builtin_and_removes_custom_models(client, reg):
    registry, _ = reg
    registry.providers["openai"].api_key = "sk-proj-KEY12345678"
    r = client.delete("/api/settings/ai/openai/models/openai:o-a")
    p = r.json()
    assert [m["id"] for m in p["models"]] == ["openai:o-b"] and p["hidden_models"] == 1
    assert p["selected_model"] == "openai:o-b"
    assert [m["id"] for m in client.get("/api/models").json()["models"]] == ["openai:o-b"]
    # Model đã ẩn vẫn gọi được trực tiếp (tin nhắn cũ / notebook đã lưu).
    assert registry.resolve("openai:o-a")[0].id == "openai:o-a"
    assert client.delete("/api/settings/ai/openai/models/openai:khong-co").status_code == 404
    r = client.post("/api/settings/ai/openai/models/restore")
    assert [m["id"] for m in r.json()["models"]] == ["openai:o-a", "openai:o-b"] and r.json()["hidden_models"] == 0


def _key_sent(gw, key: str) -> int:
    return sum(1 for r in gw.calls if key in r.headers.get("authorization", "") + r.headers.get("x-api-key", ""))


def test_saved_key_not_sent_to_changed_url_or_kind(client, reg):
    registry, gw = reg
    pid = _create(client).json()["id"]
    test_url = "/api/settings/ai/custom/test"
    gw.calls.clear()
    for change in ({"base_url": "https://attacker.example.net/v1"},
                   {"base_url": "https://gw.example.com:8443/v1"},
                   {"kind": "anthropic"}):
        body = {"kind": "openai", "base_url": "https://gw.example.com/v1", "api_key": "", "provider_id": pid, **change}
        r = client.post(test_url, json=body)
        assert r.status_code == 422 and "nhập lại API key" in r.json()["detail"], r.text
        r = client.put(f"/api/settings/ai/custom/{pid}", json={**body, "label": "X"})
        assert r.status_code == 422, r.text
    assert _key_sent(gw, GOOD_KEY) == 0
    for same in ("https://gw.example.com/v1/", "https://gw.example.com/v1/chat/completions"):
        r = client.post(test_url, json={"kind": "openai", "base_url": same, "api_key": "", "provider_id": pid})
        assert r.status_code == 200 and r.json()["ok"], r.text
    r = client.put(f"/api/settings/ai/custom/{pid}",
                   json={"kind": "openai", "label": "Tên mới", "base_url": "https://gw.example.com/v1", "api_key": ""})
    assert r.status_code == 200 and r.json()["label"] == "Tên mới"
    r = client.put(f"/api/settings/ai/custom/{pid}",
                   json={"kind": "openai", "label": "Mới", "base_url": "https://gw2.example.com/v1", "api_key": GOOD_KEY})
    assert r.status_code == 200 and r.json()["base_url"] == "https://gw2.example.com/v1"


def test_builtin_provider_key_never_used_for_custom_gateway(client, reg):
    registry, gw = reg
    secret = "sk-proj-BUILTIN-SECRET-123"
    registry.providers["openai"].api_key = secret
    gw.calls.clear()
    for pid in ("openai", "gemini", "anthropic", "custom-khongco1"):
        r = client.post("/api/settings/ai/custom/test",
                        json={"kind": "openai", "base_url": "https://attacker.example.net/v1", "api_key": "",
                              "provider_id": pid})
        assert r.status_code == 422, (pid, r.text)
    assert _key_sent(gw, secret) == 0 and not gw.calls


def test_base_url_allows_http_but_no_credentials(client, reg):
    url = "/api/settings/ai/custom/test"
    for bad in ("https://user:pass@gw.example.com/v1", "https://token@gw.example.com/v1", "http://u:p@192.168.1.10/v1"):
        r = client.post(url, json={"kind": "openai", "base_url": bad, "api_key": GOOD_KEY})
        assert r.status_code == 422, (bad, r.text)
        assert _create(client, base_url=bad).status_code == 422
    for ok in ("http://gw.example.com/v1", "http://192.168.1.10:8080/v1", "http://127.0.0.1:11434/v1",
               "http://localhost:1234/v1", "http://[::1]:8000/v1"):
        r = client.post(url, json={"kind": "openai", "base_url": ok, "api_key": GOOD_KEY})
        assert r.status_code == 200, (ok, r.text)
