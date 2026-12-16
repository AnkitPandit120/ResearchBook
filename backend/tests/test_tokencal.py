"""Hiệu chỉnh ước tính token theo hãng (services/tokencal.py): học từ số token thật hãng báo về."""

from __future__ import annotations

import json

import pytest

from app.db import connect
from app.main import app
from app.providers.registry import ModelRegistry, build_providers, get_registry
from app.services import ai_config, tokencal


@pytest.fixture(autouse=True)
def clean(client):
    def wipe():
        conn = connect()
        with conn:
            conn.execute("DELETE FROM app_settings WHERE key = ?", (tokencal.KEY,))
        conn.close()
        tokencal.reset_cache()

    wipe()
    yield
    wipe()


def test_seed_then_learn_from_real_usage():
    assert tokencal.factor("embed", "openai") == 1.84        # đo sẵn: tiếng Việt qua text-embedding-3
    assert tokencal.factor("chat", "openai") == 1.0          # chưa có số liệu
    tokencal.record("chat", "openai", 10_000, 13_000)        # lượt đầu: lấy luôn tỉ lệ thật
    assert tokencal.factor("chat", "openai") == pytest.approx(1.3)
    tokencal.record("chat", "openai", 10_000, 15_000)        # lượt sau: trung bình trượt
    assert tokencal.factor("chat", "openai") == pytest.approx(1.3 + 0.25 * (1.5 - 1.3))
    tokencal.reset_cache()                                   # đọc lại từ database
    assert tokencal.factor("chat", "openai") == pytest.approx(1.35)


def test_ignores_tiny_or_abnormal_calls():
    tokencal.record("chat", "gemini", 100, 500)              # quá nhỏ
    tokencal.record("chat", "gemini", 10_000, 50_000)        # tỉ lệ bất thường (5x)
    tokencal.record("chat", "gemini", 10_000, None)          # hãng không báo
    assert tokencal.factor("chat", "gemini") == 1.0


@pytest.fixture()
def reg(tmp_path):
    """Registry riêng: một model xAI (hãng không có API đếm token → chỉ ước lượng, không gọi mạng)."""
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "xai", "model": "grok-a", "label": "Grok A", "context_window": 200000},
    ]}), encoding="utf-8")
    registry = ModelRegistry(build_providers({}), models, ai_config.DbConfigStore())
    registry.providers["xai"].api_key = "xai-TESTKEY123456"
    app.dependency_overrides[get_registry] = lambda: registry
    yield registry
    app.dependency_overrides.pop(get_registry, None)


def test_chat_estimate_uses_learned_factor(client, reg):
    nid = client.post("/api/notebooks", json={"title": "Ước tính"}).json()["id"]
    try:
        from test_retrieval import insert_source

        conn = connect()
        insert_source(conn, nid, "Tài liệu", "Nội dung tiếng Việt để ước tính số token gửi đi. " * 300)
        conn.close()
        body = {"model": "xai:grok-a", "question": "Tóm tắt", "retrieval_mode": "full"}
        base = client.post(f"/api/notebooks/{nid}/context-estimate", json=body)
        assert base.status_code == 200, base.text
        conn = connect()
        with conn:
            ai_config._set(conn, tokencal.KEY, {"chat:xai": {"r": 1.5, "n": 3}})
        conn.close()
        tokencal.reset_cache()
        after = client.post(f"/api/notebooks/{nid}/context-estimate", json=body).json()
        assert after["estimated_input_tokens"] == pytest.approx(base.json()["estimated_input_tokens"] * 1.5, rel=0.01)
    finally:
        client.delete(f"/api/notebooks/{nid}")
