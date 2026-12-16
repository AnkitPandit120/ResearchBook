"""Bộ đọc hiểu (embedding) riêng cho từng sổ tay: mỗi bộ giữ phần mình đã đọc, đổi qua lại không phải
đọc lại nguồn không đổi; trong lúc bộ mới đang đọc thì tạm tìm bằng bộ cũ đã đọc xong.

Không gọi API thật: Embedder.embed được thay bằng hàm giả đếm số đoạn mỗi model đã đọc."""

from __future__ import annotations

from collections import Counter

import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect, migrate
from app.retrieval import choice, embedding, local_embed, retrieve
from app.retrieval.embedding import Embedder, embed_pending, index_status

GEM = "gemini:gemini-embedding-2"
OAI = "openai:text-embedding-3-large"


@pytest.fixture()
def db():
    conn = connect()
    yield conn
    conn.close()


@pytest.fixture()
def fake_api(monkeypatch):
    """Có key Gemini + OpenAI, máy chưa cài bộ chạy tại chỗ (mặc định = Gemini). Đếm đoạn mỗi model đọc."""
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(settings, "embedding_model", "")
    monkeypatch.setattr(local_embed, "_packages", False)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFAKEFAKEFAKEFAKE")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-FAKEFAKEFAKE")
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    read: Counter = Counter()

    def fake_embed(self, texts, *, query, titles=None, client=None):
        if not query:
            read[self.model] += len(texts)
        vecs = []
        for t in texts:
            hit = any(w in t.lower() for w in ("thăng long", "kinh đô", "thủ đô"))
            v = [0.0] * self.dim
            v[0 if hit else 1] = 1.0
            vecs.append(v)
        return vecs, 10 * len(texts)

    monkeypatch.setattr(Embedder, "embed", fake_embed)
    return read


@pytest.fixture()
def nid(client, db):
    nb = client.post("/api/notebooks", json={"title": "Đọc hiểu"}).json()["id"]
    yield nb
    client.delete(f"/api/notebooks/{nb}")
    with db:
        db.execute("DELETE FROM usage_log WHERE notebook_id = ?", (nb,))


def _vectors(db, source_id: str) -> Counter:
    rows = db.execute("SELECT v.model FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
                      " WHERE c.source_id = ?", (source_id,)).fetchall()
    return Counter(r[0] for r in rows)


def _chunks(db, source_id: str) -> int:
    return db.execute("SELECT COUNT(*) FROM chunks WHERE source_id = ?", (source_id,)).fetchone()[0]


# ~10 đoạn: đủ để đọc dở dang / chia nhiều lô.
TEXT = "Chương 1. Kinh tế nông nghiệp lúa nước phát triển mạnh.\n\n" * 400 + "Chương 2. Thủ đô dời về Thăng Long."


# ------------------------------------------------------------------ migration


def test_migration_015_keeps_vectors_and_allows_one_per_model(tmp_path):
    path = tmp_path / "old.db"
    assert migrate(path, target=14) == 14
    c = connect(path)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, created_at, updated_at)"
                  " VALUES ('s1', 'nb', 'text', 'Sử', 'ready', 't', 't')")
        c.execute("INSERT INTO chunks (id, source_id, notebook_id, position, content, search_text, char_start,"
                  " char_end) VALUES (7, 's1', 'nb', 0, 'Thăng Long', 'thang long', 0, 10)")
        c.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (7, 'local:e5:384:w256', x'00')")
    c.close()
    assert migrate(path) >= 15
    c = connect(path)
    try:
        assert [tuple(r) for r in c.execute("SELECT chunk_id, model FROM chunk_vectors")] == [(7, "local:e5:384:w256")]
        assert c.execute("SELECT embedding FROM notebooks").fetchone()[0] is None
        with c:  # cùng đoạn, model khác: giữ cả hai (trước đây model sau ghi đè model trước)
            c.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (7, 'openai:x:1024', x'01')")
        assert c.execute("SELECT COUNT(*) FROM chunk_vectors WHERE chunk_id = 7").fetchone()[0] == 2
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        with c:  # xoá nguồn -> vector của MỌI model bị xoá theo
            c.execute("DELETE FROM sources WHERE id = 's1'")
        assert c.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0] == 0
    finally:
        c.close()


# ------------------------------------------------------------------ đổi bộ qua lại không đọc lại


def test_switching_back_reuses_vectors_and_only_reads_changed_sources(db, nid, fake_api):
    read = fake_api
    e = insert_source(db, nid, "Nguồn E", TEXT)
    c = insert_source(db, nid, "Nguồn C", TEXT.replace("Thăng Long", "Hoa Lư"))
    n_e, n_c = _chunks(db, e), _chunks(db, c)

    # Chưa chọn gì: dùng bộ mặc định (Gemini, hãng đầu tiên có key).
    assert choice.reader_for(db, nid).spec == GEM
    assert embed_pending(nid) == n_e + n_c and read["gemini-embedding-2"] == n_e + n_c

    # A -> B: OpenAI đọc từ đầu (lần đầu dùng bộ này).
    choice.set_choice(db, nid, OAI)
    assert embed_pending(nid) == n_e + n_c and read["text-embedding-3-large"] == n_e + n_c
    # B -> A: Gemini đã đọc rồi, nguồn không đổi -> KHÔNG đọc lại, không tốn phí.
    choice.set_choice(db, nid, GEM)
    assert embed_pending(nid) == 0 and read["gemini-embedding-2"] == n_e + n_c
    assert index_status(db, nid)["phase"] == "ready"

    # Thêm nguồn F: bộ đang chọn (Gemini) chỉ đọc F; OpenAI không tự chạy.
    f = insert_source(db, nid, "Nguồn F", "Phụ lục. " * 300)
    n_f = _chunks(db, f)
    assert embed_pending(nid) == n_f and read["gemini-embedding-2"] == n_e + n_c + n_f
    assert read["text-embedding-3-large"] == n_e + n_c
    # Quay lại OpenAI: chỉ phải đọc F (phần đã đọc của E, C vẫn còn).
    choice.set_choice(db, nid, OAI)
    assert embed_pending(nid) == n_f and read["text-embedding-3-large"] == n_e + n_c + n_f

    # Xoá E rồi up lại E: vector cũ của MỌI bộ bị xoá theo; bộ đang chọn chỉ đọc E mới.
    assert set(_vectors(db, e)) == {"gemini:gemini-embedding-2:768", "openai:text-embedding-3-large:1024"}
    with db:
        db.execute("DELETE FROM sources WHERE id = ?", (e,))
    assert not _vectors(db, e)
    e2 = insert_source(db, nid, "Nguồn E", TEXT)
    before = read["text-embedding-3-large"]
    assert embed_pending(nid) == n_e and read["text-embedding-3-large"] == before + n_e
    # Về Gemini: chỉ E mới cần đọc.
    choice.set_choice(db, nid, GEM)
    assert embed_pending(nid) == _chunks(db, e2)


def test_search_uses_previous_embedder_until_new_one_finishes(db, nid, fake_api, monkeypatch):
    insert_source(db, nid, "Sử", TEXT)
    choice.set_choice(db, nid, GEM)
    embed_pending(nid)
    gem_key = "gemini:gemini-embedding-2:768"
    total = choice.for_notebook(db, nid).total

    # Đổi sang OpenAI, chưa đọc gì: vẫn tìm bằng Gemini (đã đọc xong), giao diện báo rõ.
    choice.set_choice(db, nid, OAI)
    nb = choice.for_notebook(db, nid)
    assert nb.reader.key == "openai:text-embedding-3-large:1024" and nb.searcher.key == gem_key
    st = index_status(db, nid)
    assert st["embedding"] == OAI and st["phase"] == "indexing" and st["embedded"] == 0
    assert st["search_label"] == "Gemini Embedding 2"
    r = retrieve(db, nid, "kinh đô ở đâu", mode="search", top_k=1)
    assert "semantic" in r.retrievers and "Thăng Long" in r.chunks[0].content

    opts = {o["id"]: o for o in choice.options(db, nid)}
    assert opts[GEM]["searching"] and not opts[OAI]["searching"] and opts[OAI]["selected"]
    assert opts[GEM]["sources_done"] == opts[GEM]["sources_total"] == 1 and opts[OAI]["sources_done"] == 0

    # OpenAI đọc được một phần: Gemini vẫn đọc nhiều hơn -> vẫn tìm bằng Gemini.
    embed_pending(nid, max_chunks=3)
    assert choice.for_notebook(db, nid).searcher.key == gem_key
    assert choice.options(db, nid)[2]["sources_done"] == 0  # nguồn chưa đọc trọn thì chưa tính
    # OpenAI đọc xong: chuyển hẳn sang OpenAI.
    embed_pending(nid)
    nb = choice.for_notebook(db, nid)
    assert nb.searcher.key == nb.reader.key and nb.embedded(nb.reader) == total
    assert index_status(db, nid)["search_label"] is None
    assert not any(o["searching"] for o in choice.options(db, nid))

    # Bộ cũ không dùng được nữa (xoá key Gemini) thì không tạm dùng nó.
    choice.set_choice(db, nid, None)          # về mặc định = Gemini... nhưng Gemini mất key
    monkeypatch.setenv("GEMINI_API_KEY", "")
    nb = choice.reader_for(db, nid)
    assert nb.spec == "openai:text-embedding-3-small"  # mặc định chuyển sang OpenAI
    found = choice.for_notebook(db, nid)
    assert found.searcher.key == "openai:text-embedding-3-large:1024"  # đã đọc xong, còn key


def test_switching_mid_run_stops_old_embedder(db, nid, fake_api, monkeypatch):
    read = fake_api
    sid = insert_source(db, nid, "Sử", TEXT)
    n = _chunks(db, sid)
    assert n > 4
    monkeypatch.setattr(embedding, "BATCH", 2)
    choice.set_choice(db, nid, GEM)
    original = Embedder.embed

    def embed_then_switch(self, texts, **kw):
        out = original(self, texts, **kw)
        if self.model == "gemini-embedding-2":  # người dùng đổi bộ ngay sau lô đầu tiên
            conn = connect()
            try:
                choice.set_choice(conn, nid, OAI)
            finally:
                conn.close()
        return out

    monkeypatch.setattr(Embedder, "embed", embed_then_switch)
    assert embed_pending(nid) == 2 + n
    assert read["gemini-embedding-2"] == 2           # bộ vừa bỏ dừng sau lô đang chạy (không trả tiền thêm)
    assert read["text-embedding-3-large"] == n       # bộ mới đọc tiếp ngay trong cùng lượt


def test_unavailable_choice_falls_back_to_default(db, nid, fake_api, monkeypatch):
    insert_source(db, nid, "Sử", TEXT)
    choice.set_choice(db, nid, OAI)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    nb = choice.reader_for(db, nid)
    assert nb.chosen == OAI and nb.spec == GEM and nb.unavailable == "Chưa có API key của OpenAI."
    st = index_status(db, nid)
    assert st["embedding"] == GEM and "Chưa có API key của OpenAI." in st["message"]
    assert "Gemini Embedding 2" in st["message"]
    # Hãng bị tắt tạm trong Cài đặt cũng vậy.
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-FAKEFAKEFAKE")
    monkeypatch.setattr(choice, "_disabled", lambda: {"openai"})
    assert choice.reader_for(db, nid).unavailable == "OpenAI đang được tắt tạm trong Cài đặt."


# ------------------------------------------------------------------ API


def test_embedding_options_and_choice_api(client, db, nid, fake_api, monkeypatch):
    insert_source(db, nid, "Sử", TEXT)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    opts = {o["id"]: o for o in client.get(f"/api/notebooks/{nid}/embeddings").json()}
    assert {"local", GEM, OAI, "openai:text-embedding-3-small"} <= set(opts)
    assert opts["local"]["available"] is False and opts["local"]["reason"] == "Máy chưa cài bộ đọc hiểu chạy trên máy."
    assert opts[OAI]["available"] is False and opts[OAI]["reason"] == "Chưa có API key của OpenAI."
    g = opts[GEM]
    assert g["available"] and g["selected"] and g["is_default"] and g["embedded"] == 0 and g["total"] > 0
    assert g["pending_tokens"] > 0 and g["estimated_cost"] == pytest.approx(g["pending_tokens"] * 0.20 / 1e6, abs=1e-6)

    # Không chọn được bộ thiếu key / bộ không có trong danh sách / sai kiểu.
    r = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": OAI})
    assert r.status_code == 422 and "Chưa có API key của OpenAI" in r.json()["detail"]
    assert client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": "openai:gpt-9"}).status_code == 422
    assert client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": "x", "y": 1}).status_code == 422
    assert client.put("/api/notebooks/khong-co/embedding", json={"embedding": None}).status_code == 404

    # Chọn Gemini, đọc xong -> đọc nốt không tốn gì; về mặc định bằng null.
    st = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": GEM}).json()
    assert st["embedding"] == GEM and st["phase"] == "indexing"
    embed_pending(nid)
    g = {o["id"]: o for o in client.get(f"/api/notebooks/{nid}/embeddings").json()}[GEM]
    assert g["embedded"] == g["total"] and g["pending_tokens"] == 0 and g["estimated_cost"] == 0
    assert client.get(f"/api/notebooks/{nid}/index-status").json()["phase"] == "ready"
    assert client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": None}).status_code == 200
    assert db.execute("SELECT embedding FROM notebooks WHERE id = ?", (nid,)).fetchone()[0] is None


def test_embedding_off_disables_choice(client, nid, monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "off")
    opts = client.get(f"/api/notebooks/{nid}/embeddings").json()
    assert opts and not any(o["available"] for o in opts)
    r = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": "local"})
    assert r.status_code == 422
    assert client.get(f"/api/notebooks/{nid}/index-status").json()["enabled"] is False


def test_vector_key_roundtrip_with_colon_in_model_name(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-FAKEFAKEFAKE")
    monkeypatch.setattr(choice, "_disabled", lambda: set())
    emb = choice.from_vector_key("openai:some/model:free:512")
    assert emb is not None and emb.model == "some/model:free" and emb.dim == 512
    assert emb.key == "openai:some/model:free:512"
    assert choice.from_vector_key("openai:text-embedding-3-large:1024").dim == 1024
    assert choice.from_vector_key("rac") is None
    assert "api_key" not in repr(emb) and "FAKE" not in repr(emb)
