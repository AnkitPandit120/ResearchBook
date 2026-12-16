"""RAG: mã hoá (nhúng) chạy trên máy, tìm lai từ khoá + ý nghĩa, đoạn kề, câu hỏi tiếp nối, trạng thái chỉ mục.

Test với model THẬT chỉ chạy khi máy đã có model (backend/.models) và thư viện; không thì bỏ qua.
Không có test nào tải model hay gọi mạng.
"""

from __future__ import annotations

import pytest
from test_retrieval import _novel, insert_source

from app.chat.service import contextual_query
from app.db import connect
from app.providers.base import ChatMessage
from app.retrieval import local_embed, retrieve
from app.retrieval.embedding import EmbeddingRetriever, embed_pending, index_status
from app.retrieval.lexical import LexicalRetriever
from app.retrieval.local_embed import LocalEmbedder

REAL = local_embed.packages_available() and local_embed.model_ready()


@pytest.fixture()
def db():
    conn = connect()
    yield conn
    conn.close()


@pytest.mark.skipif(not REAL, reason="chưa có model nhúng chạy trên máy")
def test_local_model_understands_vietnamese_meaning():
    emb = LocalEmbedder()
    docs = ["Năm 1010, Lý Thái Tổ dời đô từ Hoa Lư ra Đại La và đổi tên thành Thăng Long.",
            "Lúa nước là cây trồng chính của đồng bằng sông Cửu Long.",
            "Chiếc chòi nhỏ bên bờ kênh được ông Năm giữ suốt ba mươi năm."]
    dv, tokens = emb.embed(docs, query=False)
    assert len(dv) == 3 and len(dv[0]) == local_embed.DIM and tokens > 0
    [qv], _ = emb.embed(["kinh đô được chuyển đi đâu"], query=True)  # không trùng từ "dời đô" / "Thăng Long"
    sims = [sum(a * b for a, b in zip(qv, d)) for d in dv]
    assert max(range(3), key=lambda i: sims[i]) == 0
    assert abs(sum(x * x for x in qv) - 1) < 1e-3  # đã chuẩn hoá


@pytest.mark.skipif(not REAL, reason="chưa có model nhúng chạy trên máy")
def test_hybrid_search_with_local_model_and_index_status(db, client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "embedding_provider", "local")  # conftest tắt nhúng cho các test khác
    nid = client.post("/api/notebooks", json={"title": "RAG"}).json()["id"]
    try:
        insert_source(db, nid, "Sử", "Chương 1. Kinh tế nông nghiệp lúa nước phát triển mạnh.\n\n" * 20
                      + "Chương 2. Năm 1010 nhà Lý chuyển trung tâm quyền lực về Thăng Long.")
        st = index_status(db, nid)
        assert st["enabled"] and st["provider"] == "local" and st["phase"] in ("indexing", "ready")
        emb = LocalEmbedder()
        assert embed_pending(nid, emb) == st["total"] - st["embedded"]
        st = index_status(db, nid)
        assert st["phase"] == "ready" and st["embedded"] == st["total"] > 0
        # "kinh đô" không có trong tài liệu: từ khoá không thấy, ý nghĩa thì có.
        r = retrieve(db, nid, "kinh đô ở đâu", mode="search", top_k=1,
                     retrievers=[LexicalRetriever(), EmbeddingRetriever(emb)])
        assert "Thăng Long" in r.chunks[0].content and "semantic" in r.retrievers
        # Chạy trên máy: miễn phí, không ghi vào nhật ký chi phí.
        n = db.execute("SELECT COUNT(*) FROM usage_log WHERE kind = 'embedding' AND notebook_id = ?", (nid,)).fetchone()[0]
        assert n == 0
        assert client.get(f"/api/notebooks/{nid}/index-status").json()["phase"] == "ready"
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_index_status_api_without_embedder(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "embedding_provider", "off")
    nid = client.post("/api/notebooks", json={"title": "Tắt"}).json()["id"]
    try:
        st = client.get(f"/api/notebooks/{nid}/index-status").json()
        assert st["enabled"] is False and st["phase"] == "off"
        assert client.get("/api/notebooks/khong-co/index-status").status_code == 404
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_neighbor_chunks_give_continuous_context(db, client):
    nid = client.post("/api/notebooks", json={"title": "Kề"}).json()["id"]
    try:
        insert_source(db, nid, "Truyện", _novel(6))
        # focus_tokens=0: tắt "đọc trọn chương" (câu hỏi gọi đúng tên chương 3) để chỉ thử phần đoạn kề.
        base = retrieve(db, nid, "chương 3", mode="search", top_k=2, retrievers=[LexicalRetriever()], focus_tokens=0)
        wide = retrieve(db, nid, "chương 3", mode="search", top_k=2, retrievers=[LexicalRetriever()], neighbors=1,
                        focus_tokens=0)
        assert len(wide.chunks) > len(base.chunks)
        positions = {(c.source_id, c.position) for c in wide.chunks}
        for c in base.chunks:  # có đoạn liền trước hoặc liền sau của mỗi đoạn liên quan
            assert (c.source_id, c.position - 1) in positions or (c.source_id, c.position + 1) in positions
        order = [(c.source_id, c.position) for c in wide.chunks]
        assert order == sorted(order)  # xếp theo thứ tự đọc
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_followup_question_borrows_previous_question():
    hist = [ChatMessage("user", "Bà Năm kể chuyện gì về chiếc chòi?"), ChatMessage("assistant", "Bà kể...")]
    assert contextual_query("tại sao vậy?", hist) == "Bà Năm kể chuyện gì về chiếc chòi?\ntại sao vậy?"
    long_q = "Nhân vật Hoàng về miền Tây để tìm ai và vì sao?"
    assert contextual_query(long_q, hist) == long_q  # câu hỏi đủ ý: giữ nguyên
    assert contextual_query("tại sao vậy?", []) == "tại sao vậy?"


# ------------------------------------------------------------------ đoạn dài hơn 512 token: chia khúc


def test_split_windows_covers_whole_body_with_overlap():
    from app.retrieval.local_embed import CLS_ID, EOS_ID, MAX_HEADER_TOKENS, WINDOW_TOKENS, split_windows

    head = [101, 102]
    short = list(range(1000, 1200))
    assert split_windows(head, short) == [[CLS_ID, *head, *short, EOS_ID]]  # vừa một khúc: giữ nguyên

    body = list(range(1000, 3000))  # 2.000 token
    tokens = ["▁w" if i % 3 == 0 else "x" for i in range(len(body))]
    wins = split_windows(head, body, tokens, max_tokens=512, overlap=64)
    assert len(wins) > 1 and all(len(w) <= 512 for w in wins)
    assert all(w[0] == CLS_ID and w[-1] == EOS_ID and w[1:3] == head for w in wins)
    parts = [w[3:-1] for w in wins]
    assert parts[0][0] == body[0] and parts[-1][-1] == body[-1]  # phủ từ đầu tới cuối
    assert set().union(*map(set, parts)) == set(body)  # không sót token nào
    for a, b in zip(parts, parts[1:]):
        assert len(set(a) & set(b)) >= 64  # chồng lấn
    for p in parts[1:-1]:  # khúc giữa bắt đầu ở đầu một từ
        assert tokens[body.index(p[0])].startswith("▁")
    # Tiêu đề quá dài bị cắt bớt, khúc vẫn <= 512.
    wins = split_windows(list(range(500)), body)
    assert all(len(w) <= WINDOW_TOKENS and w[1:1 + MAX_HEADER_TOKENS] == list(range(MAX_HEADER_TOKENS)) for w in wins)


def test_cosine_scores_take_best_window(monkeypatch):
    import builtins

    from app.retrieval.embedding import _cosine_scores, pack

    q = [1.0, 0.0]
    rows = [
        {"chunk_id": 1, "vector": pack([0.0, 1.0]) + pack([0.6, 0.8])},  # khúc 2 khớp: 0.6
        {"chunk_id": 2, "vector": pack([0.9, 0.436])},                    # một vector: 0.9
        {"chunk_id": 3, "vector": pack([0.0, 1.0])},                      # điểm 0: không liên quan -> bỏ
        {"chunk_id": 4, "vector": b"\x00" * 5},                           # hỏng: bỏ qua
    ]
    want = {1: 0.6, 2: 0.9}
    got = {cid: s for s, cid in _cosine_scores(q, rows)}
    assert got.keys() == want.keys() and all(abs(got[k] - want[k]) < 1e-5 for k in want)
    # Bản thuần Python (máy không có numpy) cho cùng kết quả.
    real_import = builtins.__import__

    def no_numpy(name, *a, **kw):
        if name == "numpy":
            raise ImportError
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", no_numpy)
    got = {cid: s for s, cid in _cosine_scores(q, rows)}
    assert got.keys() == want.keys() and all(abs(got[k] - want[k]) < 1e-5 for k in want)


@pytest.mark.skipif(not REAL, reason="chưa có model nhúng chạy trên máy")
def test_long_passage_tail_is_searchable():
    """Câu nằm ở CUỐI một đoạn dài > 512 token. Bản cũ (cắt 512) cho đoạn có câu đó và đoạn không có
    câu đó CÙNG một vector; bản chia khúc phân biệt được và xếp đúng đoạn lên trước."""
    from app.retrieval.embedding import _cosine_scores, pack

    emb = LocalEmbedder()
    filler = "Đồng lúa chín vàng trải dài, người dân trong xóm tất bật gặt hái và phơi thóc trên sân. " * 40
    tail = "Cuối cùng, ông Tư kể rằng chiếc ghe bầu chở muối từ Bạc Liêu đã bị đắm ở cửa biển Gành Hào."
    texts = [filler, filler + tail, "Ghe chở hàng thường neo ở chợ nổi Cái Răng vào buổi sáng."]
    groups, tokens = emb.embed_passages(texts, ["Sổ tay"] * 3)
    assert len(groups[1]) > 2 and len(groups[2]) == 1 and tokens > 512
    assert all(abs(sum(x * x for x in v) - 1) < 1e-3 for g in groups for v in g)
    [qv], _ = emb.embed(["chuyến ghe muối bị chìm ở đâu"], query=True)
    rows = [{"chunk_id": i, "vector": b"".join(pack(v) for v in g)} for i, g in enumerate(groups[:2])]
    score = {cid: s for s, cid in _cosine_scores(qv, rows)}
    assert score[1] > score[0] + 0.02
    old, _ = emb.embed(texts[:2], query=False, titles=["Sổ tay"] * 2)  # bản cũ: không phân biệt được
    assert abs(sum(a * b for a, b in zip(qv, old[0])) - sum(a * b for a, b in zip(qv, old[1]))) < 1e-3
    # Đoạn ngắn: một khúc, như bản cũ (lệch rất nhỏ do model int8 chạy chung lô với các khúc khác).
    old, _ = emb.embed(texts[2:], query=False, titles=["Sổ tay"])
    assert sum(a * b for a, b in zip(old[0], groups[2][0])) > 0.99
