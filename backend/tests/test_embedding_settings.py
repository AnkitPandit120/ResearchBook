"""Bước 3 của bộ đọc hiểu: bộ gán sẵn cho sổ tay MỚI và dữ liệu đọc hiểu đã lưu (xem / xoá)."""

from __future__ import annotations

import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect
from app.retrieval import choice, embedding, local_embed
from app.retrieval.embedding import Embedder, embed_pending
from app.services import ai_config


@pytest.fixture()
def api_keys(monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(local_embed, "_packages", False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-FAKEFAKEFAKE")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFAKEFAKEFAKEFAKE")
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)

    def fake(self, texts, *, query, titles=None, client=None):
        return [[1.0] + [0.0] * (self.dim - 1) for _ in texts], len(texts)

    monkeypatch.setattr(Embedder, "embed", fake)
    yield
    ai_config.set_new_notebook_embedding(None)


def _embedding_of(nid: str) -> str | None:
    conn = connect()
    try:
        return conn.execute("SELECT embedding FROM notebooks WHERE id = ?", (nid,)).fetchone()[0]
    finally:
        conn.close()


def test_new_notebooks_get_chosen_embedder_old_ones_do_not_change(client, api_keys, monkeypatch):
    old = client.post("/api/notebooks", json={"title": "Cũ"}).json()["id"]
    created = []
    try:
        data = client.get("/api/settings/embedding").json()
        assert data["new_notebooks"] is None and data["default"] == "gemini:gemini-embedding-2"
        choices = {c["id"]: c for c in data["choices"]}
        assert choices["openai:text-embedding-3-large"]["available"]
        assert choices["voyage:voyage-4"]["available"] is False
        assert choices["voyage:voyage-4"]["reason"] == "Chưa có API key của Voyage AI."
        # Không chọn được bộ chưa có key / không có trong danh sách.
        assert client.put("/api/settings/embedding/new-notebooks", json={"embedding": "voyage:voyage-4"}).status_code == 422
        assert client.put("/api/settings/embedding/new-notebooks", json={"embedding": "openai:x"}).status_code == 422

        r = client.put("/api/settings/embedding/new-notebooks", json={"embedding": "openai:text-embedding-3-large"})
        assert r.status_code == 200 and r.json()["new_notebooks"] == "openai:text-embedding-3-large"
        new = client.post("/api/notebooks", json={"title": "Mới"}).json()["id"]
        created.append(new)
        assert _embedding_of(new) == "openai:text-embedding-3-large"
        assert _embedding_of(old) is None  # sổ tay đã có không đổi theo (không tự đọc lại, không tốn phí)
        assert client.get(f"/api/notebooks/{new}/index-status").json()["embedding"] == "openai:text-embedding-3-large"

        # Về "bộ mặc định".
        assert client.put("/api/settings/embedding/new-notebooks", json={"embedding": None}).json()["new_notebooks"] is None
        plain = client.post("/api/notebooks", json={"title": "Thường"}).json()["id"]
        created.append(plain)
        assert _embedding_of(plain) is None
    finally:
        for nid in [old, *created]:
            client.delete(f"/api/notebooks/{nid}")


def test_storage_lists_and_deletes_unused_embedders(client, api_keys):
    nid = client.post("/api/notebooks", json={"title": "Kho"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Sử", "Chương 1. Lúa nước.\n\n" * 400)
        total = choice.coverage(conn, nid)[0]
        choice.set_choice(conn, nid, "openai:text-embedding-3-large")
        embed_pending(nid)
        choice.set_choice(conn, nid, "gemini:gemini-embedding-2")
        embed_pending(nid)

        items = {x["key"]: x for x in client.get("/api/settings/embedding/storage").json()}
        big = items["openai:text-embedding-3-large:1024"]
        assert big["label"] == "OpenAI Embedding 3 Large" and big["provider"] == "openai"
        assert big["chunks"] == total and big["bytes"] == total * 1024 * 4 and big["notebooks"] == 1
        assert big["in_use"] == 0
        gem = items["gemini:gemini-embedding-2:768"]
        # Database test dùng chung: sổ tay của test khác cũng có thể đang dùng Gemini (bộ mặc định ở đây).
        assert gem["in_use"] >= 1 and gem["bytes"] >= total * 768 * 4

        # Bộ sổ tay đang dùng: không xoá (xoá xong phải đọc lại từ đầu, có thể tốn phí).
        r = client.delete("/api/settings/embedding/storage", params={"key": "gemini:gemini-embedding-2:768"})
        assert r.status_code == 409 and "sổ tay dùng" in r.json()["detail"]
        # Bộ không còn dùng: xoá được, sổ tay vẫn tìm bằng bộ đang chọn.
        r = client.delete("/api/settings/embedding/storage", params={"key": "openai:text-embedding-3-large:1024"})
        left = [x["key"] for x in r.json()]
        assert r.status_code == 200 and "openai:text-embedding-3-large:1024" not in left
        assert "gemini:gemini-embedding-2:768" in left
        assert choice.coverage(conn, nid)[2] == {"gemini:gemini-embedding-2:768": (total, choice.coverage(conn, nid)[1])}
        # Quay lại OpenAI thì phải đọc lại (dữ liệu đã xoá).
        choice.set_choice(conn, nid, "openai:text-embedding-3-large")
        assert embed_pending(nid) == total
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")
        conn = connect()
        with conn:
            conn.execute("DELETE FROM usage_log WHERE notebook_id = ?", (nid,))
        conn.close()


def test_old_local_vectors_are_labelled():
    assert choice.vector_label("local:multilingual-e5-small:384:v0") == (
        "Multilingual E5 Small (chạy trên máy, bản mã hoá cũ)", "local")
    assert choice.vector_label("voyage:voyage-4:1024:r1") == ("Voyage 4 (bản mã hoá cũ)", "voyage")
    assert choice.vector_label("openrouter:nvidia/nemotron-3.5-embed-8b:free:1024:r1") == (
        "NVIDIA Nemotron 3.5 Embed 8B (miễn phí, bản mã hoá cũ)", "openrouter")
    assert choice.vector_label("openrouter:nvidia/nemotron-3.5-embed-8b:free:1024") == (
        "NVIDIA Nemotron 3.5 Embed 8B (miễn phí)", "openrouter")
    assert choice.vector_label("openai:text-embedding-ada-002:768") == ("text-embedding-ada-002 (OpenAI)", "openai")
