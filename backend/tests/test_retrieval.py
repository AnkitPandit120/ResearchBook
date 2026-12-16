"""Test truy xuất: FTS5/BM25 tiếng Việt, lọc nguồn đang bật, chế độ gửi toàn bộ,
mở rộng bằng retriever khác (giả lập embedding)."""

from __future__ import annotations

import sqlite3

import pytest
from conftest import FIXTURES, wait_for_source

from app.db import connect, new_id, now_iso
from app.retrieval import Hit, RetrievedChunk, Scope, retrieve
from app.retrieval.lexical import build_match
from app.services.chunker import chunk_text, estimate_tokens
from app.services.vi_text import chunk_search_text, query_terms, tone_variants

# ------------------------------------------------------------------ dữ liệu mẫu

DOCS = {
    "dbp": (
        "Điện Biên Phủ",
        "# Chiến dịch Điện Biên Phủ\n\n"
        "Chiến dịch Điện Biên Phủ diễn ra từ ngày 13 tháng 3 đến ngày 7 tháng 5 năm 1954 "
        "tại lòng chảo Mường Thanh. Đại tướng Võ Nguyên Giáp là tổng chỉ huy.\n\n"
        "Chiến thắng này buộc Pháp ký Hiệp định Genève, chấm dứt chiến tranh ở Đông Dương.",
    ),
    "go": (
        "Đồ gỗ",
        "Cửa hàng chuyên bán đồ gỗ mỹ nghệ ở làng Đồng Kỵ, Bắc Ninh. "
        "Giá bán phụ thuộc vào loại gỗ và độ tinh xảo của hoa văn.",
    ),
    "ban": (
        "Bàn ghế",
        "Cái bàn học bằng gỗ thông. Bạn tôi mua một bản đồ thế giới treo trên tường. "
        "Ban chấp hành họp vào thứ hai.",
    ),
    "hoa": (
        "Hoà bình",
        "Hội nghị bàn về hoà bình và thuỷ lợi ở đồng bằng sông Cửu Long.",
    ),
}


def insert_source(conn, notebook_id, title, text, *, enabled=True, status="ready"):
    """Chèn nguồn + chunk trực tiếp (dùng đúng hàm chia đoạn thật)."""
    sid, ts = new_id(), now_iso()
    chunks = chunk_text(text)
    with conn:
        conn.execute(
            "INSERT INTO sources (id, notebook_id, type, title, status, enabled, char_count,"
            " token_estimate, created_at, updated_at) VALUES (?, ?, 'text', ?, ?, ?, ?, ?, ?, ?)",
            (sid, notebook_id, title, status, int(enabled), len(text), estimate_tokens(text), ts, ts),
        )
        conn.execute("INSERT INTO source_contents (source_id, text) VALUES (?, ?)", (sid, text))
        conn.executemany(
            "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page,"
            " page_end, heading, char_start, char_end, token_estimate)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (sid, notebook_id, c.position, c.content, chunk_search_text(c.heading, c.content),
                 c.page, c.page_end, c.heading, c.char_start, c.char_end, c.token_estimate)
                for c in chunks
            ],
        )
    return sid


@pytest.fixture()
def db():
    conn = connect()
    yield conn
    conn.close()


@pytest.fixture()
def nb(client, db):
    """Notebook có 4 nguồn mẫu. Trả về (notebook_id, {khoá: source_id})."""
    nid = client.post("/api/notebooks", json={"title": "Truy xuất"}).json()["id"]
    ids = {key: insert_source(db, nid, title, text) for key, (title, text) in DOCS.items()}
    yield nid, ids
    client.delete(f"/api/notebooks/{nid}")


def search(db, nid, query, **kw):
    kw.setdefault("mode", "search")
    return retrieve(db, nid, query, **kw)


def titles(result):
    return [c.source_title for c in result.chunks]


# ------------------------------------------------------------------ tiện ích tiếng Việt


def test_tone_variants_and_query_terms():
    assert tone_variants("hoà") == {"hoà", "hòa"}
    assert tone_variants("thủy") == {"thủy", "thuỷ"}
    assert tone_variants("quý") == {"quý"}       # "qu" là phụ âm, không đổi
    assert tone_variants("hoàng") == {"hoàng"}
    assert query_terms("Chiến dịch Điện Biên Phủ diễn ra khi nào?") == [
        "chiến", "dịch", "điện", "biên", "phủ", "diễn"
    ]
    # Câu chỉ toàn hư từ: giữ lại thay vì trả về rỗng.
    assert query_terms("là gì vậy?") == ["là", "gì", "vậy"]
    assert query_terms("   ?!  ") == []


def test_build_match_quotes_everything():
    m = build_match('Điện Biên "Phủ" OR NOT -x*', accent_sensitive=False)
    # Mọi từ đều nằm trong ngoặc kép -> cú pháp FTS5 của người dùng không có tác dụng.
    assert m is not None
    assert '"dien"' not in m  # bỏ dấu là việc của tokenizer, chỉ đổi đ -> d
    assert '"Dien"' not in m
    for clause in m.split(" OR "):
        assert clause.startswith('"') and clause.endswith('"')
    assert build_match("?!", accent_sensitive=True) is None


# ------------------------------------------------------------------ tìm kiếm


def test_accented_query_finds_right_source(db, nb):
    nid, ids = nb
    r = search(db, nid, "Chiến dịch Điện Biên Phủ diễn ra khi nào?")
    assert r.mode == "search"
    assert r.chunks[0].source_id == ids["dbp"]
    assert r.chunks[0].score == 1.0
    assert "1954" in r.chunks[0].content


def test_unaccented_query_still_matches(db, nb):
    nid, ids = nb
    r = search(db, nid, "chien dich dien bien phu")
    assert r.chunks and r.chunks[0].source_id == ids["dbp"]
    r = search(db, nid, "vo nguyen giap")
    assert r.chunks[0].source_id == ids["dbp"]


def test_accents_disambiguate_ban_ban_ban(db, nb):
    """"bán" (sell), "bàn" (table), "bạn" (friend) giống nhau khi bỏ dấu."""
    nid, ids = nb
    r = search(db, nid, "giá bán")
    assert r.chunks[0].source_id == ids["go"]
    assert r.chunks[0].scores["fts.exact"] > 0

    r = search(db, nid, "cái bàn học")
    assert r.chunks[0].source_id == ids["ban"]

    # Không dấu: không phân biệt được, nhưng vẫn tìm thấy cả hai nguồn.
    r = search(db, nid, "ban")
    assert {ids["go"], ids["ban"]} <= {c.source_id for c in r.chunks}


def test_wrong_accent_still_found(db, nb):
    """Gõ sai dấu ("Điên Biên") vẫn tìm được nhờ chỉ mục không dấu."""
    nid, ids = nb
    r = search(db, nid, "Điên Biên Phu")
    assert r.chunks[0].source_id == ids["dbp"]


def test_tone_placement_variants(db, nb):
    """Văn bản viết "hoà/thuỷ" (kiểu mới), người dùng gõ "hòa/thủy" (kiểu cũ)."""
    nid, ids = nb
    # Chỉ dùng hai từ có hai kiểu đặt dấu: điểm "exact" > 0 chứng tỏ biến thể đã được thử.
    r = search(db, nid, "hòa thủy")
    assert r.chunks[0].source_id == ids["hoa"]
    assert r.chunks[0].scores["fts.exact"] == 1.0


def test_decomposed_unicode_query(db, nb):
    """Câu hỏi dạng NFD (dấu rời, hay gặp khi copy từ PDF/macOS) vẫn khớp."""
    import unicodedata

    nid, ids = nb
    r = search(db, nid, unicodedata.normalize("NFD", "Mường Thanh"))
    assert r.chunks[0].source_id == ids["dbp"]
    assert r.chunks[0].scores["fts.exact"] > 0


def test_phrase_bonus(db, client):
    """Đoạn chứa đúng cụm "việt nam" xếp trên đoạn chỉ chứa rời "việt" và "nam"."""
    nid = client.post("/api/notebooks", json={"title": "Cụm từ"}).json()["id"]
    try:
        # Cùng độ dài, cùng số lần xuất hiện "việt" và "nam": chỉ khác ở chỗ liền nhau.
        loose = insert_source(db, nid, "Rời", "Nam bộ có người Việt sinh sống.")
        exact = insert_source(db, nid, "Cụm", "Ở Việt Nam có nhiều người sinh sống.")
        r = search(db, nid, "Việt Nam")
        assert [c.source_id for c in r.chunks[:2]] == [exact, loose]
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_fts_syntax_in_query_is_safe(db, nb):
    nid, _ = nb
    for q in ['"', "AND OR NOT", "dien* NEAR(", "bán)", "a:b", "ĐỒ GỖ ^ -"]:
        search(db, nid, q)  # không được ném lỗi


def test_result_fields_and_ordering(db, nb):
    nid, ids = nb
    r = search(db, nid, "gỗ")
    assert r.retrievers == ["fts"]
    scores = [c.score for c in r.chunks]
    assert scores == sorted(scores, reverse=True)
    for c in r.chunks:
        assert isinstance(c, RetrievedChunk)
        assert c.source_id in ids.values()
        assert 0 < c.score <= 1
        assert c.page is None  # nguồn văn bản không có trang
        text = db.execute("SELECT text FROM source_contents WHERE source_id = ?", (c.source_id,)).fetchone()[0]
        assert text[c.char_start:c.char_end] == c.content


def test_top_k_and_token_budget(db, client):
    nid = client.post("/api/notebooks", json={"title": "Lớn"}).json()["id"]
    try:
        text = "\n\n".join(
            f"Đoạn số {i}. Thủ đô Hà Nội có nhiều di tích lịch sử và danh lam thắng cảnh. " * 20
            for i in range(30)
        )
        insert_source(db, nid, "Hà Nội", text)
        r = search(db, nid, "Hà Nội di tích", top_k=3)
        assert len(r.chunks) == 3
        r = search(db, nid, "Hà Nội di tích", top_k=10, max_tokens=1000)
        assert r.used_tokens <= 1000 or len(r.chunks) == 1
        assert len(r.chunks) < 10
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_no_match_falls_back_to_leading_chunks(db, nb):
    nid, ids = nb
    r = search(db, nid, "xyzzy quantum")
    assert r.mode == "search"
    assert "Không tìm thấy" in r.reason
    assert r.chunks and all(c.position == 0 for c in r.chunks)
    assert [c.source_id for c in r.chunks] == list(ids.values())  # theo thứ tự nguồn


# ------------------------------------------------------------------ chỉ nguồn đang bật


def test_only_enabled_ready_sources(db, client, nb):
    nid, ids = nb
    client.patch(f"/api/sources/{ids['dbp']}", json={"enabled": False})
    r = search(db, nid, "Điện Biên Phủ")
    assert ids["dbp"] not in {c.source_id for c in r.chunks}
    assert r.source_count == 3

    # Nguồn đang xử lý / lỗi cũng không được dùng.
    insert_source(db, nid, "Đang xử lý", "Điện Biên Phủ năm 1954", status="processing")
    insert_source(db, nid, "Lỗi", "Điện Biên Phủ năm 1954", status="error")
    assert search(db, nid, "Điện Biên Phủ").source_count == 3

    client.patch(f"/api/notebooks/{nid}/sources/enabled", json={"enabled": False})
    r = retrieve(db, nid, "Điện Biên Phủ")
    assert r.mode == "none" and r.chunks == []


def test_other_notebooks_are_isolated(db, client, nb):
    nid, _ = nb
    other = client.post("/api/notebooks", json={"title": "Khác"}).json()["id"]
    try:
        insert_source(db, other, "Bí mật", "Mật mã kho báu ở Côn Đảo.")
        r = search(db, nid, "kho báu Côn Đảo")
        assert all(c.source_title != "Bí mật" for c in r.chunks)
    finally:
        client.delete(f"/api/notebooks/{other}")


def test_source_ids_filter(db, nb):
    nid, ids = nb
    r = search(db, nid, "gỗ", source_ids=[ids["ban"]])
    assert {c.source_id for c in r.chunks} == {ids["ban"]}
    assert retrieve(db, nid, "gỗ", source_ids=[]).mode == "none"


# ------------------------------------------------------------------ chế độ gửi toàn bộ


def test_auto_uses_full_mode_for_small_sources(db, nb):
    nid, ids = nb
    r = retrieve(db, nid, "câu hỏi bất kỳ")
    assert r.mode == "full"
    assert r.retrievers == []
    assert {c.source_id for c in r.chunks} == set(ids.values())
    # Theo thứ tự nguồn rồi vị trí, không theo điểm.
    assert [c.source_id for c in r.chunks] == list(ids.values())


def test_full_mode_reassembles_original_text(db, client):
    """Chế độ full cắt phần chồng lấn: ghép các đoạn lại = văn bản gốc."""
    nid = client.post("/api/notebooks", json={"title": "Ghép"}).json()["id"]
    try:
        text = "\n\n".join(
            " ".join(f"Câu thứ {i}-{j} nói về lịch sử Huế và sông Hương." for j in range(12))
            for i in range(25)
        )
        sid = insert_source(db, nid, "Huế", text)
        n_chunks = db.execute("SELECT COUNT(*) FROM chunks WHERE source_id = ?", (sid,)).fetchone()[0]
        assert n_chunks > 3
        r = retrieve(db, nid, "Huế", mode="full")
        assert r.mode == "full" and len(r.chunks) == n_chunks
        rebuilt = ""
        for c in r.chunks:
            assert text[c.char_start:c.char_end] == c.content
            rebuilt += text[len(rebuilt):c.char_start] + c.content
        assert rebuilt == text
        # Không gửi trùng: tổng token xấp xỉ token của văn bản gốc.
        assert r.used_tokens <= estimate_tokens(text) * 1.1
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_auto_switches_to_search_when_too_big(db, nb, monkeypatch):
    from app.config import settings

    nid, _ = nb
    monkeypatch.setattr(settings, "full_context_max_tokens", 20)
    r = retrieve(db, nid, "Điện Biên Phủ")
    assert r.mode == "search"
    assert "dùng tìm kiếm" in r.reason
    assert r.full_budget_tokens == 20

    # FULL_CONTEXT_MAX_TOKENS=0: luôn tìm kiếm.
    monkeypatch.setattr(settings, "full_context_max_tokens", 0)
    assert retrieve(db, nid, "gỗ").mode == "search"


def test_context_window_limits_full_mode(db, nb):
    nid, _ = nb
    total = retrieve(db, nid, "x").total_source_tokens
    # Model có context window nhỏ: nguồn chiếm > 50% -> tìm kiếm.
    assert retrieve(db, nid, "gỗ", context_window=total).mode == "search"
    assert retrieve(db, nid, "gỗ", context_window=total * 2 + 10).mode == "full"
    # Người dùng ép "full" nhưng vượt context window -> vẫn phải tìm kiếm.
    r = retrieve(db, nid, "gỗ", mode="full", context_window=total)
    assert r.mode == "search" and "quá lớn" in r.reason
    # Ép "full" không có context window: luôn gửi toàn bộ.
    assert retrieve(db, nid, "gỗ", mode="full").mode == "full"


# ------------------------------------------------------------------ mở rộng (embedding sau này)


class FakeEmbeddingRetriever:
    """Giả lập retriever ngữ nghĩa: biết "chiến tranh" liên quan tới nguồn Điện Biên Phủ
    dù không trùng từ khoá nào."""

    name = "embedding"

    def __init__(self, target_source: str):
        self.target_source = target_source
        self.calls: list[Scope] = []

    def search(self, conn: sqlite3.Connection, query: str, scope: Scope, limit: int) -> list[Hit]:
        self.calls.append(scope)
        rows = conn.execute(
            "SELECT id FROM chunks WHERE source_id = ? ORDER BY position", (self.target_source,)
        ).fetchall()
        return [Hit(r[0], 0.9 - i * 0.1) for i, r in enumerate(rows)][:limit]


def test_pluggable_retriever_is_fused(db, nb):
    from app.retrieval.lexical import LexicalRetriever

    nid, ids = nb
    fake = FakeEmbeddingRetriever(ids["dbp"])
    r = search(db, nid, "xung đột vũ trang", retrievers=[LexicalRetriever(), fake])
    assert r.retrievers == ["fts", "embedding"]
    assert fake.calls and set(fake.calls[0].source_ids) == set(ids.values())
    assert r.chunks[0].source_id == ids["dbp"]
    assert "embedding" in r.chunks[0].scores

    # Kết hợp: tài liệu khớp cả hai retriever xếp trên tài liệu chỉ khớp một.
    r = search(db, nid, "gỗ", retrievers=[LexicalRetriever(), FakeEmbeddingRetriever(ids["ban"])])
    assert r.chunks[0].source_id == ids["ban"]  # "ban" có "gỗ thông" + embedding
    assert set(r.chunks[0].scores) >= {"fts", "embedding"}


def test_retriever_out_of_scope_hits_are_dropped(db, client, nb):
    nid, ids = nb
    client.patch(f"/api/sources/{ids['dbp']}", json={"enabled": False})
    leaky = FakeEmbeddingRetriever(ids["dbp"])  # cố trả về đoạn của nguồn đã tắt
    r = search(db, nid, "chiến tranh", retrievers=[leaky])
    assert ids["dbp"] not in {c.source_id for c in r.chunks}


# ------------------------------------------------------------------ PDF có số trang + API


def test_pdf_pages_in_results_and_api(client, db):
    nid = client.post("/api/notebooks", json={"title": "PDF"}).json()["id"]
    try:
        pdf = (FIXTURES / "sample.pdf").read_bytes()
        r = client.post(
            f"/api/notebooks/{nid}/sources/upload",
            files=[("files", ("lich-su.pdf", pdf, "application/pdf"))],
        )
        wait_for_source(client, r.json()["created"][0]["id"])

        res = retrieve(db, nid, "Ngô Quyền Bạch Đằng", mode="search")
        assert res.chunks[0].page is not None and res.chunks[0].page_end is not None
        assert res.chunks[0].page <= 2 <= res.chunks[0].page_end

        r = client.post(f"/api/notebooks/{nid}/retrieve", json={"query": "chieu doi do", "mode": "search"})
        assert r.status_code == 200
        body = r.json()
        assert body["mode"] == "search"
        top = body["chunks"][0]
        assert {"chunk_id", "source_id", "page", "page_end", "score", "content"} <= top.keys()
        assert top["page_end"] == 3

        assert client.post(f"/api/notebooks/{nid}/retrieve", json={"query": "x"}).json()["mode"] == "full"
        assert client.post(f"/api/notebooks/{nid}/retrieve", json={"query": "x", "mode": "bad"}).status_code == 422
        assert client.post("/api/notebooks/nope/retrieve", json={"query": "x"}).status_code == 404
    finally:
        client.delete(f"/api/notebooks/{nid}")


# ------------------------------------------------------------------ ngữ cảnh "rộng" + bản đồ nguồn

def _novel(chapters: int, paras: int = 6) -> str:
    """Truyện giả: nhiều chương (tiêu đề markdown), chương nào cũng nhắc "ngoại truyện"."""
    out = []
    for c in range(1, chapters + 1):
        title = f"NGOẠI TRUYỆN {c - 20}: CHUYỆN NHỎ" if c > 20 else f"CHƯƠNG {c}: HỒI THỨ {c}"
        out.append(f"## {title}")
        for p in range(paras):
            out.append(f"Đoạn {p} của chương {c}. Nhân vật nhắc tới ngoại truyện và chính truyện "
                       f"trong một buổi chiều ở miền Tây, kể về chiếc chòi giữ tên. " * 6)
    return "\n\n".join(out)


def test_outline_lists_sections_of_enabled_sources(db, client):
    from app.retrieval.service import build_outline, resolve_scope

    nid = client.post("/api/notebooks", json={"title": "Truyện"}).json()["id"]
    try:
        insert_source(db, nid, "Phần 1", _novel(22, paras=2))
        insert_source(db, nid, "Tắt", _novel(3, paras=1), enabled=False)
        scope, _ = resolve_scope(db, nid)
        outline = build_outline(db, scope)
        assert outline.startswith("- Phần 1 (22 mục)")
        assert "CHƯƠNG 1: HỒI THỨ 1" in outline and "NGOẠI TRUYỆN 2: CHUYỆN NHỎ" in outline
        assert "Tắt" not in outline  # chỉ nguồn đang bật
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_wide_search_scales_with_context_window_and_spreads_over_sections(db, client):
    from app.retrieval.service import MAX_PER_SECTION, WIDE_TOP_K, wide_top_k

    assert wide_top_k(None) == 8 and wide_top_k(32_000) == 8          # model nhỏ: giữ mặc định
    assert wide_top_k(1_000_000) == WIDE_TOP_K                         # model lớn: nhiều đoạn hơn
    nid = client.post("/api/notebooks", json={"title": "Lớn"}).json()["id"]
    try:
        insert_source(db, nid, "Truyện", _novel(30))
        r = retrieve(db, nid, "ngoại truyện chính truyện", mode="search", context_window=1_000_000)
        assert len(r.chunks) == WIDE_TOP_K
        per_heading: dict[str | None, int] = {}
        for c in r.chunks:
            per_heading[c.heading] = per_heading.get(c.heading, 0) + 1
        # Ngữ cảnh đa dạng: không dồn vào vài chương (tối đa MAX_PER_SECTION đoạn mỗi chương).
        assert len(per_heading) >= WIDE_TOP_K // MAX_PER_SECTION
        assert max(per_heading.values()) <= MAX_PER_SECTION
        small = retrieve(db, nid, "ngoại truyện chính truyện", mode="search", context_window=32_000)
        assert len(small.chunks) <= 8
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_pasted_sentence_puts_its_passage_first(client, db):
    """Người dùng dán nguyên một câu trong tài liệu: đoạn chứa đúng câu đó đứng đầu, dù tìm theo ý nghĩa thích một
    đoạn "na ná" hơn (trộn RRF từng đẩy đoạn đúng xuống - scripts/eval_suite.py)."""
    from app.retrieval.lexical import LexicalRetriever

    nid = client.post("/api/notebooks", json={"title": "Nguyên văn"}).json()["id"]
    try:
        a = insert_source(db, nid, "Biên bản", "Hội nghị bàn về kế hoạch tác chiến mùa xuân năm sau đã kết thúc trong "
                                               "không khí khẩn trương. Các đơn vị nhận lệnh chuẩn bị lương thực.")
        b = insert_source(db, nid, "Hồi ký", "Kế hoạch tác chiến mùa xuân được bàn lại nhiều lần trong hội nghị, ai "
                                             "cũng khẩn trương vì năm sau sẽ là năm quyết định.")
        sentence = "Hội nghị bàn về kế hoạch tác chiến mùa xuân năm sau đã kết thúc trong không khí khẩn trương"
        retrievers = [LexicalRetriever(), FakeEmbeddingRetriever(b)]   # tìm theo ý nghĩa chỉ thấy đoạn "na ná"
        assert search(db, nid, sentence, retrievers=retrievers).chunks[0].source_id == a
        assert "verbatim" in search(db, nid, sentence, retrievers=retrievers).chunks[0].scores
        quoted = f"Câu “{sentence}.” nghĩa là gì?"                     # câu dán trong ngoặc kép, kèm lời hỏi
        assert search(db, nid, quoted, retrievers=retrievers).chunks[0].source_id == a
        # Câu hỏi ngắn bình thường: giữ cách trộn cũ.
        assert search(db, nid, "kế hoạch tác chiến", retrievers=retrievers).chunks[0].source_id == b
    finally:
        client.delete(f"/api/notebooks/{nid}")
