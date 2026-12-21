"""Bước 2 của bộ đọc hiểu: gọi API embedding của Voyage AI, Cohere, Jina AI, OpenRouter (+ OpenAI, Gemini),
tự thử lại khi bị giới hạn tốc độ, báo lỗi lên giao diện, và nhập / kiểm tra key trên web.

Tất cả đều dùng server giả (httpx.MockTransport): không gọi API thật, không tốn tiền."""

from __future__ import annotations

import json
import math

import httpx
import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect
from app.retrieval import choice, embedding, local_embed
from app.retrieval.embedding import Embedder, EmbeddingError, embed_pending, index_status
from app.routers import embedding_settings


def _call(emb: Embedder, handler, texts=("Đoạn A", "Đoạn B"), *, query=False, titles=("Sách - Chương 1", None)):
    seen: dict = {}

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return handler(request, seen["body"])

    with httpx.Client(transport=httpx.MockTransport(wrapped)) as c:
        vecs, tokens = emb.embed(list(texts), query=query, titles=list(titles) if titles else None, client=c)
    return seen, vecs, tokens


def _vec(dim: int, first: float = 3.0, second: float = 4.0) -> list[float]:
    return [first, second] + [0.0] * (dim - 2)


def _openai_like(n: int, dim: int, usage: dict) -> dict:
    # Trả NGƯỢC thứ tự: app phải xếp lại theo "index".
    return {"data": [{"index": i, "embedding": _vec(dim, i + 1.0, 0.0)} for i in reversed(range(n))], "usage": usage}


# ------------------------------------------------------------------ hình dạng request từng hãng


def test_voyage_request_shape():
    emb = Embedder("voyage", "voyage-4", "pa-KEY", "https://voyage.test/v1", 1024)
    seen, vecs, tokens = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(2, 1024, {"total_tokens": 9})))
    assert seen["url"] == "https://voyage.test/v1/embeddings" and seen["auth"] == "Bearer pa-KEY"
    b = seen["body"]
    assert b["model"] == "voyage-4" and b["input_type"] == "document" and b["output_dimension"] == 1024
    assert b["input"] == ["Sách - Chương 1\n\nĐoạn A", "Đoạn B"]  # tên nguồn / chương đi kèm đoạn
    assert tokens == 9 and len(vecs) == 2 and vecs[0][0] == pytest.approx(1.0) and vecs[1][0] == pytest.approx(1.0)
    assert emb.price_per_m == 0.06 and emb.key == "voyage:voyage-4:1024"
    seen, _, _ = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(1, 1024, {"total_tokens": 2})),
                       texts=("câu hỏi",), query=True, titles=None)
    assert seen["body"]["input_type"] == "query" and seen["body"]["input"] == ["câu hỏi"]


def test_cohere_request_shape():
    emb = Embedder("cohere", "embed-v5.0-pro", "co-KEY", "https://cohere.test", 1024)

    def handler(r, b):
        return httpx.Response(200, json={"embeddings": {"float": [_vec(1024), _vec(1024)]},
                                         "meta": {"billed_units": {"input_tokens": 12}}})

    seen, vecs, tokens = _call(emb, handler)
    assert seen["url"] == "https://cohere.test/v2/embed" and seen["auth"] == "Bearer co-KEY"
    b = seen["body"]
    assert b["input_type"] == "search_document" and b["embedding_types"] == ["float"] and b["output_dimension"] == 1024
    assert b["texts"][0].startswith("Sách - Chương 1") and tokens == 12
    assert vecs[0][:2] == [pytest.approx(0.6), pytest.approx(0.8)]
    seen, _, _ = _call(emb, lambda r, b: httpx.Response(200, json={"embeddings": {"float": [_vec(1024)]}}),
                       texts=("hỏi",), query=True, titles=None)
    assert seen["body"]["input_type"] == "search_query"


def test_jina_request_shape():
    emb = Embedder("jina", "jina-embeddings-v5-text-small", "jina_KEY", "https://jina.test/v1", 1024)
    seen, vecs, tokens = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(2, 1024, {"total_tokens": 5})))
    assert seen["url"] == "https://jina.test/v1/embeddings"
    assert seen["body"]["task"] == "retrieval.passage" and seen["body"]["dimensions"] == 1024 and tokens == 5
    seen, _, _ = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(1, 1024, {"prompt_tokens": 1})),
                       texts=("hỏi",), query=True, titles=None)
    assert seen["body"]["task"] == "retrieval.query"


def test_openrouter_truncates_matryoshka_and_adds_query_instruction():
    emb = Embedder("openrouter", "qwen/qwen3-embedding-8b", "sk-or-KEY", "https://or.test/api/v1", 1024)
    # Model trả 4096 chiều (OpenRouter không nhận tham số số chiều): app cắt còn 1024 rồi chuẩn hoá lại.
    seen, vecs, tokens = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(2, 4096, {"prompt_tokens": 8})))
    b = seen["body"]
    assert seen["url"] == "https://or.test/api/v1/embeddings" and "dimensions" not in b
    assert b["input_type"] == "document" and b["encoding_format"] == "float" and tokens == 8
    assert len(vecs[0]) == 1024 and math.isclose(sum(x * x for x in vecs[0]), 1.0, rel_tol=1e-6)
    seen, _, _ = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(1, 4096, {"prompt_tokens": 3})),
                       texts=("Bà Năm là ai?",), query=True, titles=None)
    assert seen["body"]["input"][0].startswith("Instruct: ") and seen["body"]["input"][0].endswith("Query: Bà Năm là ai?")
    assert seen["body"]["input_type"] == "query"
    free = Embedder("openrouter", "nvidia/nemotron-3.5-embed-8b:free", "k", "https://or.test/api/v1", 1024)
    seen, _, _ = _call(free, lambda r, b: httpx.Response(200, json=_openai_like(1, 4096, {})), texts=("hỏi",),
                       query=True, titles=None)
    assert seen["body"]["input"] == ["hỏi"]  # không có câu dẫn riêng: dùng input_type của OpenRouter
    assert free.price_per_m == 0.0 and free.key == "openrouter:nvidia/nemotron-3.5-embed-8b:free:1024"


def test_openai_large_asks_for_1024_dimensions():
    emb = choice.make("openai:text-embedding-3-large", {"OPENAI_API_KEY": "sk-x"}, set())
    seen, _, _ = _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(2, 1024, {"prompt_tokens": 4})))
    assert seen["url"] == "https://api.openai.com/v1/embeddings" and seen["body"]["dimensions"] == 1024


def test_wrong_dimension_and_http_errors_are_reported():
    emb = Embedder("voyage", "voyage-4", "pa-KEY", "https://voyage.test/v1", 1024)
    with pytest.raises(EmbeddingError, match="512 chiều, cần 1024"):
        _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(2, 512, {})))
    with pytest.raises(EmbeddingError, match="trả về 1 vector cho 2 đoạn"):
        _call(emb, lambda r, b: httpx.Response(200, json=_openai_like(1, 1024, {})))
    with pytest.raises(EmbeddingError) as e:
        _call(emb, lambda r, b: httpx.Response(401, json={"detail": "bad key pa-KEY"}))
    assert e.value.auth and "từ chối API key" in e.value.message and "pa-KEY" not in e.value.message
    with pytest.raises(EmbeddingError) as e:
        _call(emb, lambda r, b: httpx.Response(429, headers={"retry-after": "7"}))
    assert e.value.retryable and e.value.retry_after == 7 and e.value.message.startswith("Voyage AI ")

    def boom(r, b):
        raise httpx.ConnectError("mất mạng")

    with pytest.raises(EmbeddingError) as e:
        _call(emb, boom)
    assert e.value.status is None and e.value.retryable and "Không kết nối được Voyage AI" in e.value.message


# ------------------------------------------------------------------ đọc nền: thử lại, báo lỗi


@pytest.fixture()
def voyage_nb(client, monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(local_embed, "_packages", False)
    monkeypatch.setenv("VOYAGE_API_KEY", "pa-FAKEFAKEFAKE")
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    monkeypatch.setattr(embedding, "_sleep", lambda s: None)
    nid = client.post("/api/notebooks", json={"title": "Voyage"}).json()["id"]
    conn = connect()
    insert_source(conn, nid, "Sử", "Chương 1. Lúa nước.\n\n" * 1200)
    choice.set_choice(conn, nid, "voyage:voyage-4")
    conn.close()
    yield nid
    embedding.clear_errors()
    client.delete(f"/api/notebooks/{nid}")
    conn = connect()
    with conn:
        conn.execute("DELETE FROM usage_log WHERE notebook_id = ?", (nid,))
    conn.close()


def test_rate_limit_retries_with_smaller_batches_and_logs_cost(voyage_nb, monkeypatch):
    sizes: list[int] = []

    def fake(self, texts, *, query, titles=None, client=None):
        sizes.append(len(texts))
        if len(sizes) == 1:
            raise EmbeddingError("Voyage AI báo vượt giới hạn tốc độ hoặc hạn mức (HTTP 429).", status=429)
        return [[1.0] + [0.0] * (self.dim - 1) for _ in texts], 100 * len(texts)

    monkeypatch.setattr(Embedder, "embed", fake)
    conn = connect()
    try:
        total = choice.coverage(conn, voyage_nb)[0]
        assert total > 2
        assert embed_pending(voyage_nb) == total
        assert sizes[0] == min(embedding.BATCH, total) and sizes[1] == sizes[0] // 2  # lô nhỏ lại sau 429
        assert index_status(conn, voyage_nb)["phase"] == "ready"
        cost = conn.execute("SELECT SUM(cost_usd), SUM(input_tokens) FROM usage_log WHERE notebook_id = ?"
                            " AND kind = 'embedding'", (voyage_nb,)).fetchone()
        assert cost[1] == 100 * total and cost[0] == pytest.approx(100 * total * 0.06 / 1e6, abs=1e-5)
    finally:
        conn.close()


def test_rejected_key_is_reported_and_not_retried_until_fixed(voyage_nb, monkeypatch):
    calls = []

    def rejected(self, texts, **kw):
        calls.append(len(texts))
        raise EmbeddingError("Voyage AI từ chối API key (key sai hoặc đã bị thu hồi).", status=401)

    monkeypatch.setattr(Embedder, "embed", rejected)
    assert embed_pending(voyage_nb) == 0 and len(calls) == 1  # lỗi key: không thử lại vô ích
    conn = connect()
    try:
        st = index_status(conn, voyage_nb)
        assert st["phase"] == "indexing" and "từ chối API key" in st["message"] and "tự thử lại" in st["message"]
        # Giao diện hỏi trạng thái liên tục: không gọi lại API trong lúc chờ.
        assert embed_pending(voyage_nb) == 0 and len(calls) == 1
        # Đổi bộ đọc hiểu (hoặc đổi key) -> quên lỗi, thử lại ngay.
        choice.set_choice(conn, voyage_nb, "voyage:voyage-4")
        assert embed_pending(voyage_nb) == 0 and len(calls) == 2
    finally:
        conn.close()


# ------------------------------------------------------------------ Cài đặt: key của hãng embedding


@pytest.fixture()
def mock_verify(monkeypatch):
    state = {"status": 200, "valid": True, "hits": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["hits"].append((str(request.url), request.headers.get("authorization")))
        if request.url.path.endswith("/check-api-key"):
            return httpx.Response(state["status"], json={"valid": state["valid"]})
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"detail": "nope"})
        return httpx.Response(200, json=_openai_like(1, 1024, {"total_tokens": 1}))

    monkeypatch.setattr(embedding_settings, "TRANSPORT", httpx.MockTransport(handler))
    return state


def test_embedding_settings_lists_providers(client):
    data = client.get("/api/settings/embedding").json()
    providers = {p["id"]: p for p in data["providers"]}
    assert set(providers) == {"gemini", "openai", "openrouter", "voyage", "cohere", "jina"}
    assert providers["cohere"]["shared"] and providers["cohere"]["key_env"] == "COHERE_API_KEY"
    assert providers["openai"]["shared"] and not providers["voyage"]["shared"]
    assert providers["voyage"]["key_env"] == "VOYAGE_API_KEY" and providers["voyage"]["has_key"] is False
    assert [m["id"] for m in providers["voyage"]["models"]] == ["voyage:voyage-4-large", "voyage:voyage-4",
                                                              "voyage:voyage-4-lite", "voyage:voyage-context-4"]
    assert data["local"]["id"] == "local" and "local_available" in data
    assert all("api_key" not in json.dumps(p) for p in data["providers"])


def test_set_verify_and_delete_embedding_key(client, mock_verify, monkeypatch):
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    try:
        # Hãng từ chối key -> không lưu.
        mock_verify["status"] = 401
        r = client.put("/api/settings/embedding/voyage/key", json={"key": "pa-WRONGKEY123"}).json()
        assert r["ok"] is False and r["verified"] and "từ chối" in r["message"]
        assert client.get("/api/settings/embedding").json()["providers"][3]["has_key"] is False
        # Key đúng -> lưu, chỉ trả 4 ký tự cuối; gửi thử bằng model rẻ nhất.
        mock_verify["status"] = 200
        r = client.put("/api/settings/embedding/voyage/key", json={"key": "pa-GOODKEY1234"}).json()
        assert r["ok"] and r["verified"] and r["provider"]["key_hint"] == "…1234" and r["provider"]["has_key"]
        assert "pa-GOODKEY1234" not in json.dumps(r)
        url, auth = mock_verify["hits"][-1]
        assert url == "https://api.voyageai.com/v1/embeddings" and auth == "Bearer pa-GOODKEY1234"
        assert embedding_settings.keystore.current("VOYAGE_API_KEY") == "pa-GOODKEY1234"
        # Hãng bận / mất mạng -> vẫn lưu, báo chưa kiểm tra được.
        mock_verify["status"] = 503
        r = client.put("/api/settings/embedding/jina/key", json={"key": "jina_KEY5678"}).json()
        assert r["ok"] and r["verified"] is False and "chưa kiểm tra được" in r["message"]
        # Cohere: dùng API kiểm tra key miễn phí.
        mock_verify.update(status=200, valid=False)
        r = client.put("/api/settings/embedding/cohere/key", json={"key": "co-BADKEY9999"}).json()
        assert r["ok"] is False and mock_verify["hits"][-1][0] == "https://api.cohere.com/v1/check-api-key"
        mock_verify["valid"] = True
        assert client.put("/api/settings/embedding/cohere/key", json={"key": "co-GOODKEY999"}).json()["ok"]
        # Key dùng chung với phần trò chuyện thì nhập ở mục AI & API key.
        r = client.put("/api/settings/embedding/openai/key", json={"key": "sk-proj-ABCDEFGH"})
        assert r.status_code == 409 and "AI & API key" in r.json()["detail"]
        assert client.put("/api/settings/embedding/khong-co/key", json={"key": "abcdefgh1"}).status_code == 404
        assert client.put("/api/settings/embedding/voyage/key", json={"key": "có dấu cách"}).status_code == 422
        # Xoá key.
        r = client.delete("/api/settings/embedding/voyage/key").json()
        assert r["ok"] and r["provider"]["has_key"] is False
        assert embedding_settings.keystore.current("VOYAGE_API_KEY") == ""
    finally:
        client.delete("/api/settings/embedding/cohere/key")
        for env in ("VOYAGE_API_KEY", "JINA_API_KEY"):
            embedding_settings.keystore.write(env, None)


def test_saved_key_makes_provider_selectable_for_notebook(client, mock_verify, monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    nid = client.post("/api/notebooks", json={"title": "Chọn"}).json()["id"]
    try:
        opts = {o["id"]: o for o in client.get(f"/api/notebooks/{nid}/embeddings").json()}
        assert opts["cohere:embed-v5.0-pro"]["available"] is False
        assert opts["cohere:embed-v5.0-pro"]["reason"] == "Chưa có API key của Cohere."
        assert "voyage:voyage-4-lite" in opts and "openrouter:nvidia/nemotron-3.5-embed-8b:free" in opts
        response = client.put("/api/settings/ai/cohere/key", json={"key": "co-GOODKEY999", "verify": False})
        assert response.json()["ok"]
        opts = {o["id"]: o for o in client.get(f"/api/notebooks/{nid}/embeddings").json()}
        assert opts["cohere:embed-v5.0-pro"]["available"] is True
        st = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": "cohere:embed-v5.0-pro"}).json()
        assert st["embedding"] == "cohere:embed-v5.0-pro" and st["label"] == "Cohere Embed 5 Pro"
    finally:
        client.delete("/api/settings/ai/cohere/key")
        client.delete(f"/api/notebooks/{nid}")


def test_usage_report_names_embedding_only_providers(client):
    from app.services import budget

    nid = client.post("/api/notebooks", json={"title": "Chi phí"}).json()["id"]
    try:
        budget.record("embedding", notebook_id=nid, model_id="voyage:voyage-4:1024", provider="voyage",
                      usage={"input_tokens": 1000, "output_tokens": 0, "cost_usd": 0.00006})
        rows = client.get("/api/usage?days=1").json()
        found = [m for m in json.loads(json.dumps(rows)).get("by_model", []) if m.get("model_id") == "voyage:voyage-4:1024"]
        assert found and found[0]["provider_label"] == "Voyage AI · tìm theo ý nghĩa" and found[0]["label"] == "voyage-4"
    finally:
        conn = connect()
        with conn:
            conn.execute("DELETE FROM usage_log WHERE notebook_id = ?", (nid,))
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


# ------------------------------------------------------------------ bước 5: đọc theo ngữ cảnh


def test_voyage_context_request_shape():
    emb = Embedder("voyage", "voyage-context-4", "pa-KEY", "https://voyage.test/v1", 1024)
    assert emb.contextual and emb.price_per_m == 0.12

    def handler(r, b):
        # Trả NGƯỢC thứ tự ở cả hai tầng: app phải xếp lại theo "index".
        return httpx.Response(200, json={
            "data": [{"index": gi, "data": [{"index": ci, "embedding": _vec(1024, gi + 1.0, ci + 1.0)}
                                            for ci in reversed(range(len(g)))]}
                     for gi, g in reversed(list(enumerate(b["inputs"])))],
            "usage": {"total_tokens": 42}})

    seen: dict = {}

    def wrapped(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return handler(request, seen["body"])

    with httpx.Client(transport=httpx.MockTransport(wrapped)) as c:
        out, tokens = emb.embed_groups([["Đoạn 1", "Đoạn 2", "Đoạn 3"], ["Đoạn A"]], client=c)
    assert seen["url"] == "https://voyage.test/v1/contextualizedembeddings"
    b = seen["body"]
    assert b["inputs"] == [["Đoạn 1", "Đoạn 2", "Đoạn 3"], ["Đoạn A"]] and b["input_type"] == "document"
    assert b["output_dimension"] == 1024 and tokens == 42
    assert [len(g) for g in out] == [3, 1]
    # Đúng thứ tự: đoạn thứ 2 của nhóm 1 có (1, 2) trước khi chuẩn hoá.
    assert out[0][1][0] == pytest.approx(1 / math.sqrt(5)) and out[0][1][1] == pytest.approx(2 / math.sqrt(5))
    # Câu hỏi: mỗi câu một "tài liệu" riêng, input_type = query.
    seen2, vecs, _ = _call(emb, handler, texts=("Bà Năm là ai?",), query=True, titles=None)
    assert seen2["url"].endswith("/contextualizedembeddings")
    assert seen2["body"]["inputs"] == [["Bà Năm là ai?"]] and seen2["body"]["input_type"] == "query" and len(vecs) == 1


def test_openrouter_context_regroups_flat_response():
    emb = Embedder("openrouter", "perplexity/pplx-embed-v2-context-0.6b", "sk-or", "https://or.test/api/v1", 1024)
    seen: dict = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        items, k = [], 0
        for di, g in enumerate(seen["body"]["input"]):
            for _ in g:
                items.append({"index": k, "document_index": di, "embedding": _vec(2048, di + 1.0, k + 1.0)})
                k += 1
        return httpx.Response(200, json={"data": list(reversed(items)), "usage": {"prompt_tokens": 9}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        out, tokens = emb.embed_groups([["a", "b"], ["c"]], client=c)
    assert seen["body"]["input"] == [["a", "b"], ["c"]] and seen["body"]["input_type"] == "document"
    assert "dimensions" not in seen["body"] and tokens == 9
    assert [len(g) for g in out] == [2, 1] and len(out[0][0]) == 1024  # 2048 chiều cắt còn 1024 (Matryoshka)
    assert out[1][0][0] == pytest.approx(2 / math.sqrt(4 + 9))  # nhóm 2: (2, 3)
    with pytest.raises(EmbeddingError, match="không hỗ trợ đọc theo ngữ cảnh"):
        Embedder("openrouter", "qwen/qwen3-embedding-8b", "k", "https://x", 1024).embed_groups([["a"]])


def test_contextual_reading_sends_consecutive_groups_per_source(voyage_nb, monkeypatch):
    from app.services.chunker import chunk_text

    conn = connect()
    try:
        choice.set_choice(conn, voyage_nb, "voyage:voyage-context-4")
        # Nguồn thứ hai, đủ dài để chia nhiều nhóm.
        long_text = "".join(f"Chương {i}. Bà Năm kể chuyện chiếc chòi bên kênh lần thứ {i}.\n\n" * 30 for i in range(40))
        insert_source(conn, voyage_nb, "Truyện dài", long_text)
        total = choice.coverage(conn, voyage_nb)[0]
    finally:
        conn.close()
    monkeypatch.setattr(embedding, "CONTEXT_TOKENS", 3000)
    calls: list[list[str]] = []

    def fake_groups(self, groups, *, client=None):
        calls.extend(groups)
        return [[[1.0] + [0.0] * (self.dim - 1) for _ in g] for g in groups], sum(len(g) for g in groups)

    def no_flat(self, *a, **kw):
        raise AssertionError("đoạn tài liệu của bộ đọc theo ngữ cảnh phải gửi theo nhóm")

    monkeypatch.setattr(Embedder, "embed_groups", fake_groups)
    monkeypatch.setattr(Embedder, "embed", no_flat)
    assert embed_pending(voyage_nb) == total
    assert sum(len(g) for g in calls) == total and len(calls) > 2
    # Tên nguồn đứng đầu mỗi nhóm; phần chồng lấn giữa hai đoạn liền nhau không bị lặp trong cùng nhóm.
    assert all(g[0].startswith(("Sử\n\n", "Truyện dài\n\n")) for g in calls)
    chunks = chunk_text(long_text)
    assert any(c.char_start < p.char_end for p, c in zip(chunks, chunks[1:]))  # chunker có chồng lấn thật
    conn = connect()
    try:
        assert index_status(conn, voyage_nb)["phase"] == "ready"
    finally:
        conn.close()


def test_context_groups_are_stable_and_resend_partial_group(voyage_nb, monkeypatch):
    from app.retrieval.embedding import _next_context_group

    monkeypatch.setattr(embedding, "CONTEXT_TOKENS", 3000)
    conn = connect()
    try:
        vkey = "voyage:voyage-context-4:1024"
        rows, texts = _next_context_group(conn, voyage_nb, vkey)
        assert len(rows) >= 2 and len(rows) == len(texts) and texts[0].startswith("Sử\n\n")
        assert sum(r["token_estimate"] for r in rows) <= 3000
        positions = [r["position"] for r in rows]
        assert positions == list(range(positions[0], positions[0] + len(rows)))  # liền nhau
        # Phần chồng lấn với đoạn trước bị cắt: đoạn sau gửi đi đúng phần chữ mới của nó.
        for prev, cur, text in zip(rows, rows[1:], texts[1:]):
            if cur["char_start"] < prev["char_end"]:
                cut = cur["content"][prev["char_end"] - cur["char_start"]:].lstrip()
                assert text == cut and len(text) < len(cur["content"])
            else:
                assert text == cur["content"]
        # Đọc dở nhóm đầu (chỉ đoạn đầu có vector): lượt sau vẫn gửi CẢ nhóm để cùng ngữ cảnh.
        with conn:
            conn.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')", (rows[0]["id"], vkey))
        again, _ = _next_context_group(conn, voyage_nb, vkey)
        assert [r["id"] for r in again] == [r["id"] for r in rows]
        # Cả nhóm đã đọc -> sang nhóm kế tiếp, bắt đầu ngay sau nhóm trước.
        with conn:
            conn.executemany("INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')",
                             [(r["id"], vkey) for r in rows])
        nxt, _ = _next_context_group(conn, voyage_nb, vkey)
        if nxt:
            assert nxt[0]["position"] == rows[-1]["position"] + 1
    finally:
        with conn:
            conn.execute("DELETE FROM chunk_vectors WHERE model = 'voyage:voyage-context-4:1024'")
        conn.close()
