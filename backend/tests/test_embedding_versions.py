"""Phiên bản mã hoá của vector + đường dẫn tiêu đề kèm mỗi đoạn.

- Định danh vector có thể kèm phiên bản ("...:1024:r1" = bản cũ). Đổi cách mã hoá đoạn thì vector cũ được đổi tên
  thành bản cũ: sổ tay đọc lại ở nền, trong lúc đó vẫn tìm bằng bản cũ (cùng model), đọc xong thì xoá bản cũ.
- Mỗi đoạn được mã hoá kèm "Tên nguồn — tên riêng › Chương / Mục" (kể cả bộ đọc theo ngữ cảnh: đứng đầu nhóm).
"""

from __future__ import annotations

import json

import httpx
import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect
from app.retrieval import choice, embedding, local_embed
from app.retrieval.embedding import (Embedder, EmbeddingError, breadcrumbs, embed_pending, is_current, pack,
                                     split_key)
from app.retrieval.local_embed import LocalEmbedder

REPORT = (
    "Báo cáo thường niên 2026\n\nPhần II\n\nKết quả khảo sát nông hộ\n\n"
    + "".join(f"# Chương {i}. Chủ đề số {i}\n\n" + f"Số liệu của chủ đề {i} được tổng hợp theo từng vùng.\n\n" * 90
              for i in range(1, 7))
)
# Tên nguồn — khối tiêu đề ở đầu tài liệu (đủ cả tên riêng của phần) › chương.
CRUMB = "Báo cáo 2026 — Báo cáo thường niên 2026 · Phần II · Kết quả khảo sát nông hộ"


def test_split_key_and_current_version():
    assert split_key("voyage:voyage-4:1024") == ("voyage", "voyage-4", 1024, None)
    assert split_key("voyage:voyage-4:1024:r1") == ("voyage", "voyage-4", 1024, "r1")
    assert split_key("openrouter:nvidia/nemotron-3.5-embed-8b:free:1024:r1") == (
        "openrouter", "nvidia/nemotron-3.5-embed-8b:free", 1024, "r1")
    assert split_key("local:multilingual-e5-small:384:w256") == ("local", "multilingual-e5-small", 384, "w256")
    assert split_key("rác") is None
    assert is_current("voyage:voyage-4:1024") and not is_current("voyage:voyage-4:1024:r1")
    assert is_current(LocalEmbedder().key) and not is_current("local:multilingual-e5-small:384:w128")
    # Định danh bản cũ: cùng hãng / model / số chiều, chỉ khác nhãn phiên bản.
    from dataclasses import replace

    emb = Embedder("voyage", "voyage-4", "k", "https://x", 1024)
    assert replace(emb, tag="r1").key == "voyage:voyage-4:1024:r1"
    assert LocalEmbedder(tag="w256").key == "local:multilingual-e5-small:384:w256"


@pytest.fixture()
def report_nb(client, monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(local_embed, "_packages", False)
    monkeypatch.setenv("VOYAGE_API_KEY", "pa-FAKEFAKEFAKE")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FAKEFAKEFAKE")
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    monkeypatch.setattr(embedding, "_sleep", lambda s: None)
    nid = client.post("/api/notebooks", json={"title": "Báo cáo"}).json()["id"]
    conn = connect()
    insert_source(conn, nid, "Báo cáo 2026", REPORT)
    conn.close()
    yield nid
    embedding.clear_errors()
    client.delete(f"/api/notebooks/{nid}")
    conn = connect()
    with conn:
        conn.execute("DELETE FROM usage_log WHERE notebook_id = ?", (nid,))
    conn.close()


def _rows(conn, nid):
    return conn.execute("SELECT c.id, c.source_id, c.heading, c.content, s.title FROM chunks c"
                        " JOIN sources s ON s.id = c.source_id WHERE c.notebook_id = ? ORDER BY c.position",
                        (nid,)).fetchall()


def test_breadcrumbs_carry_source_name_title_block_and_heading(report_nb):
    conn = connect()
    try:
        rows = _rows(conn, report_nb)
        crumbs = breadcrumbs(conn, rows)
    finally:
        conn.close()
    assert crumbs[-1] == CRUMB + " › Chương 6. Chủ đề số 6"
    assert all(len(c) <= embedding.BREADCRUMB_MAX_CHARS for c in crumbs)


def test_api_documents_carry_source_and_section_title(report_nb, monkeypatch):
    seen: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body["input"])
        n = len(body["input"])
        return httpx.Response(200, json={"data": [{"index": i, "embedding": [1.0] + [0.0] * 767} for i in range(n)],
                                         "usage": {"prompt_tokens": n}})

    real_client = httpx.Client
    monkeypatch.setattr(embedding.httpx, "Client",
                        lambda *a, **kw: real_client(transport=httpx.MockTransport(handler)))
    conn = connect()
    try:
        choice.set_choice(conn, report_nb, "openai:text-embedding-3-small")
        total = choice.coverage(conn, report_nb)[0]
    finally:
        conn.close()
    assert embed_pending(report_nb) == total
    texts = [t for call in seen for t in call]
    assert len(texts) == total
    # Một vector mỗi đoạn: chỉ kèm "Tên nguồn - Chương / Mục" (đường dẫn đầy đủ lặp ở mọi đoạn làm kết quả kém đi).
    assert all(t.startswith("Báo cáo 2026") and not t.startswith(CRUMB) for t in texts)
    assert any(t.startswith("Báo cáo 2026 - Chương 3. Chủ đề số 3\n\n") for t in texts)


def _context_groups(conn, nid, vkey):
    """Mọi nhóm ngữ cảnh của sổ tay, theo thứ tự đọc (đánh dấu đã đọc sau mỗi nhóm)."""
    from app.retrieval.embedding import _next_context_group

    out = []
    while True:
        rows, texts = _next_context_group(conn, nid, vkey)
        if not rows:
            return out
        out.append((rows, texts))
        with conn:
            conn.executemany("INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')",
                             [(r["id"], vkey) for r in rows])


def test_context_groups_start_at_sections_and_carry_breadcrumb(report_nb, monkeypatch):
    monkeypatch.setattr(embedding, "CONTEXT_TOKENS", 3000)
    vkey = "voyage:voyage-context-4:1024"
    conn = connect()
    try:
        groups = _context_groups(conn, report_nb, vkey)
        assert len(groups) >= 3
        for rows, texts in groups:
            assert sum(r["token_estimate"] for r in rows) <= 3000
            assert texts[0].startswith(CRUMB)  # đường dẫn tiêu đề đứng đầu nhóm
            assert all("Báo cáo 2026 —" not in t for t in texts[1:])
        # Ranh giới nhóm: hoặc nhóm trước đã đầy, hoặc nhóm sau bắt đầu ở đầu một chương.
        for (prev, _), (cur, _) in zip(groups, groups[1:]):
            used = sum(r["token_estimate"] for r in prev)
            assert used + cur[0]["token_estimate"] > 3000 or cur[0]["heading"] != prev[-1]["heading"]
        assert any(cur[0]["heading"] != prev[-1]["heading"] for (prev, _), (cur, _) in zip(groups, groups[1:]))
    finally:
        with conn:
            conn.execute("DELETE FROM chunk_vectors WHERE model = ?", (vkey,))
        conn.close()


def test_context_group_is_halved_when_provider_says_too_long(report_nb, monkeypatch):
    monkeypatch.setattr(embedding, "CONTEXT_TOKENS", 4000)
    monkeypatch.setattr(embedding, "CONTEXT_MIN_TOKENS", 300)
    sizes: list[int] = []

    def fake_groups(self, groups, *, client=None):
        [g] = groups
        if len(g) > 2:  # hãng đếm token khác app: báo nhóm quá dài
            raise EmbeddingError("Voyage AI: đầu vào quá dài.", status=400)
        sizes.append(len(g))
        return [[[1.0] + [0.0] * (self.dim - 1) for _ in g]], len(g)

    monkeypatch.setattr(Embedder, "embed_groups", fake_groups)
    conn = connect()
    try:
        choice.set_choice(conn, report_nb, "voyage:voyage-context-4")
        total = choice.coverage(conn, report_nb)[0]
    finally:
        conn.close()
    assert embed_pending(report_nb) == total
    assert sum(sizes) == total and max(sizes) <= 2
    assert embedding.last_error(report_nb) is None


def test_old_version_vectors_search_meanwhile_then_are_purged(report_nb, client, monkeypatch):
    other = client.post("/api/notebooks", json={"title": "Khác"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, other, "Tài liệu khác", "Nội dung khác.\n\n" * 50)
        choice.set_choice(conn, report_nb, "voyage:voyage-4")
        old = "voyage:voyage-4:1024:r1"
        vec = pack([1.0] + [0.0] * 1023)
        with conn:
            for nid in (report_nb, other):
                conn.executemany("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                                 [(r["id"], old, vec) for r in _rows(conn, nid)])
        nb = choice.for_notebook(conn, report_nb)
        # Bộ đang chọn đọc lại theo bản mới; trong lúc đó tìm bằng vector bản cũ của chính model đó.
        assert nb.reader.key == "voyage:voyage-4:1024" and nb.searcher.key == old
        total = nb.total
    finally:
        conn.close()

    def fake_embed(self, texts, *, query, titles=None, client=None):
        return [[1.0] + [0.0] * (self.dim - 1) for _ in texts], len(texts)

    monkeypatch.setattr(Embedder, "embed", fake_embed)
    try:
        assert embed_pending(report_nb) == total
        conn = connect()
        try:
            nb = choice.for_notebook(conn, report_nb)
            assert nb.searcher.key == "voyage:voyage-4:1024"
            counts = dict(conn.execute(
                "SELECT c.notebook_id, COUNT(*) FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
                " WHERE v.model = ? GROUP BY c.notebook_id", (old,)).fetchall())
            # Đọc xong: bản cũ của sổ tay này bị xoá, sổ tay khác (chưa đọc lại) vẫn giữ để tìm.
            assert report_nb not in counts and counts.get(other, 0) > 0
            assert [s["label"] for s in choice.storage(conn) if s["key"] == old] == ["Voyage 4 (bản mã hoá cũ)"]
        finally:
            conn.close()
    finally:
        client.delete(f"/api/notebooks/{other}")


def test_old_local_version_is_used_while_rereading(report_nb, monkeypatch):
    monkeypatch.setattr(local_embed, "_packages", True)
    monkeypatch.setattr(local_embed, "model_ready", lambda: True)   # E5 Small đã cài (thư viện + mô hình)
    monkeypatch.setattr(LocalEmbedder, "ready", lambda self: True)
    conn = connect()
    try:
        assert choice.reader_for(conn, report_nb).spec == choice.LOCAL
        with conn:
            conn.executemany("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')",
                             [(r["id"], "local:multilingual-e5-small:384:w128") for r in _rows(conn, report_nb)])
        nb = choice.for_notebook(conn, report_nb)
        assert isinstance(nb.searcher, LocalEmbedder) and nb.searcher.key.endswith(":w128")
        assert nb.reader.key == LocalEmbedder().key
        # Bản quá cũ (không có nhãn phiên bản) thì không dùng lại được.
        assert choice.from_vector_key("local:multilingual-e5-small:384") is None
    finally:
        conn.close()


def test_migration_marks_changed_encodings_as_old_version():
    import sqlite3
    from pathlib import Path

    import app

    sql = (Path(app.__file__).parent / "migrations" / "017_context_regroup.sql").read_text(encoding="utf-8")
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE chunk_vectors (chunk_id INTEGER, model TEXT, vector BLOB)")
    keys = ["openai:text-embedding-3-small:768", "voyage:voyage-context-4:1024", "voyage:voyage-4:1024",
            "openrouter:perplexity/pplx-embed-v2-context-0.6b:1024", "openrouter:qwen/qwen3-embedding-8b:1024",
            "gemini:gemini-embedding-2:768", "local:multilingual-e5-small:384:w256", "openai:text-embedding-3-large:1024:r1"]
    db.executemany("INSERT INTO chunk_vectors VALUES (1, ?, x'00')", [(k,) for k in keys])
    db.executescript(sql)
    after = [r[0] for r in db.execute("SELECT model FROM chunk_vectors ORDER BY rowid")]
    assert after == ["openai:text-embedding-3-small:768:r1", "voyage:voyage-context-4:1024:r1", "voyage:voyage-4:1024",
                     "openrouter:perplexity/pplx-embed-v2-context-0.6b:1024:r1", "openrouter:qwen/qwen3-embedding-8b:1024",
                     "gemini:gemini-embedding-2:768", "local:multilingual-e5-small:384:w256",
                     "openai:text-embedding-3-large:1024:r1"]
    assert all(choice.vector_label(k)[0].endswith("bản mã hoá cũ)") for k in after if k.endswith(":r1"))
