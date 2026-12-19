"""Đọc TRỌN phần / chương / mục mà câu hỏi gọi đúng tên (retrieval/focus.py) - cho mọi loại tài liệu có tiêu đề
mục: báo cáo nhiều phần, văn bản luật (Điều...), giáo trình tiếng Anh (Chapter...), sách nhiều chương."""

from __future__ import annotations

import pytest
from test_retrieval import insert_source

from app.db import connect
from app.retrieval import focus, retrieve
from app.retrieval.lexical import LexicalRetriever
from app.retrieval.service import build_outline, resolve_scope

FILLER = "Số liệu được thu thập từ nhiều địa phương và đối chiếu với các năm trước. "


def _report_part(roman: str, subtitle: str, sections: list[str], words: int = 260) -> str:
    """Một phần của một báo cáo nhiều tập: khối tiêu đề (tên chung + phần + tên riêng) + mục lục + các mục."""
    head = (f"**BÁO CÁO TỔNG HỢP**\n\n**PHẦN {roman}**\n\n**{subtitle}**\n\n"
            "**MỤC LỤC**\n\n" + "\n\n".join(f"Chương {c}" for c in sections) + "\n\n")
    return head + "".join(f"# Chương {c}\n\n" + FILLER * words + "\n\n" for c in sections)


@pytest.fixture()
def report(client):
    """Ba file của một báo cáo; tên riêng của các phần gần giống nhau (lần thứ nhất / thứ hai / thứ ba)."""
    nid = client.post("/api/notebooks", json={"title": "Báo cáo"}).json()["id"]
    conn = connect()
    ids = {
        2: insert_source(conn, nid, "Phần 2", _report_part("II", "KHẢO SÁT LẦN THỨ NHẤT", ["9 – Miền Bắc", "10 – Miền Nam"])),
        4: insert_source(conn, nid, "Phần 4", _report_part("IV", "KHẢO SÁT LẦN THỨ HAI",
                                                            ["25 – Phương pháp chọn mẫu", "28 – Kết quả theo vùng",
                                                             "32 – Những điểm bất thường"])),
        5: insert_source(conn, nid, "Phần 5", _report_part("V", "KIẾN NGHỊ", ["38 – Khảo sát lần thứ ba"])),
    }
    yield conn, nid, ids
    conn.close()
    client.delete(f"/api/notebooks/{nid}")


def _notebook_with(client, title: str, sources: list[tuple[str, str]]):
    nid = client.post("/api/notebooks", json={"title": title}).json()["id"]
    conn = connect()
    ids = [insert_source(conn, nid, t, text) for t, text in sources]
    return conn, nid, ids


# ------------------------------------------------------------------ chuẩn hoá số và tiêu đề


def test_tokens_normalize_numbers_in_any_style():
    same = focus.tokens
    # tiếng Việt: chữ số, chữ, số ghép, số La Mã
    assert same("Chương 12") == same("chương mười hai") == same("CHƯƠNG XII") == ["chuong", "12"]
    assert same("Điều 25") == same("điều hai mươi lăm") == ["dieu", "25"]
    assert same("lần thứ 2") == same("LẦN THỨ HAI") == ["lan", "thu", "2"]
    assert same("thứ tư") == same("thứ 4") and same("thứ nhất") == ["thu", "1"]
    assert same("Phần IV") == same("phần 4") and same("Mục 3.2") == ["muc", "3", "2"]
    # tiếng Anh
    assert same("Chapter Two") == same("chapter 2") == same("CHAPTER II") == ["chapter", "2"]
    assert same("Part twenty-first") == ["part", "21"]
    # số THỨ TỰ đứng trước từ chỉ cấu trúc (tiếng Anh / Pháp) cũng quy đổi; số đếm thì không ("3 chapters")
    assert same("the third week") == same("the 3rd week") == ["the", "week", "3"]
    assert same("3 chapters") == ["3", "chapters"]
    # Từ hay đi với số theo nghĩa khác: KHÔNG quy đổi (tránh khớp nhầm "Câu 3", "Bảng 2", "Đề 3"...).
    assert same("cậu ba nói") == ["cau", "ba", "noi"] and same("để ba mẹ yên tâm") == ["de", "ba", "me", "yen", "tam"]
    assert same("làm bằng hai tay") == ["lam", "bang", "hai", "tay"] and same("ba mẹ năm ấy") == ["ba", "me", "nam", "ay"]
    assert focus.expand_ordinals("Tuần thứ 3 học gì") == "Tuần thứ 3 học gì thứ ba"


def test_heading_phrases_split_label_and_name():
    phrases = focus._heading_phrases("Điều 5. Phạm vi điều chỉnh")
    assert ["dieu", "5"] in phrases and ["pham", "vi", "dieu", "chinh"] in phrases
    assert ["muc", "3", "2"] in focus._heading_phrases("Mục 3.2 Phương pháp")
    assert ["chapter", "2"] in focus._heading_phrases("Chapter 2: Methods of Analysis")
    # Tên quá ngắn không có số thì không dùng để khớp (dễ trùng câu hỏi bình thường).
    assert ["phuong", "phap"] not in focus._heading_phrases("Mục 3.2 Phương pháp")


# ------------------------------------------------------------------ báo cáo nhiều phần


def test_title_blocks_and_outline(report):
    conn, nid, ids = report
    blocks = focus.title_blocks(conn, list(ids.values()))
    # "BÁO CÁO TỔNG HỢP" có ở mọi file -> bỏ; "PHẦN IV" trùng tên nguồn "Phần 4" -> bỏ.
    assert blocks[ids[4]] == ["KHẢO SÁT LẦN THỨ HAI"]
    outline = build_outline(conn, resolve_scope(conn, nid)[0])
    assert "- Phần 4 — KHẢO SÁT LẦN THỨ HAI" in outline and "- Phần 2 — KHẢO SÁT LẦN THỨ NHẤT" in outline


def test_find_focus_by_part_name_label_or_chapter(report):
    conn, nid, ids = report
    scope = resolve_scope(conn, nid)[0]
    # Gọi phần bằng tên riêng (số viết khác kiểu): không nhầm "lần thứ nhất" (Phần 2), "lần thứ ba" (Chương 38).
    f = focus.find_focus(conn, scope, "Khảo sát lần thứ 2 cho thấy điều gì đáng lo nhất?")
    assert f.source_ids == [ids[4]] and not f.sections and f.labels == ["Phần 4 (KHẢO SÁT LẦN THỨ HAI)"]
    assert focus.find_focus(conn, scope, "so sánh phần IV và phần năm").source_ids == [ids[4], ids[5]]
    f = focus.find_focus(conn, scope, "tóm tắt chương hai mươi tám")
    assert f.sections == [(ids[4], "Chương 28 – Kết quả theo vùng")] and not f.source_ids
    f = focus.find_focus(conn, scope, "những điểm bất thường là gì")  # tên chương >= 3 âm tiết
    assert [h for _, h in f.sections] == ["Chương 32 – Những điểm bất thường"]
    # Phần + chương cùng lúc: chương được ghi lại để ưu tiên nhưng không lặp trong nhãn.
    f = focus.find_focus(conn, scope, "khảo sát lần thứ hai, chương 32 ra sao")
    assert f.source_ids == [ids[4]] and f.sections == [(ids[4], "Chương 32 – Những điểm bất thường")]
    assert f.labels == ["Phần 4 (KHẢO SÁT LẦN THỨ HAI)"]
    # Câu hỏi thường / chương không tồn tại: không đọc trọn gì (giữ cách tìm theo đoạn).
    assert not focus.find_focus(conn, scope, "địa phương nào có số liệu tốt nhất?")
    assert not focus.find_focus(conn, scope, "chương 2 có gì")


def test_retrieve_reads_whole_part_then_adds_related(report):
    conn, nid, ids = report
    q = "Khảo sát lần thứ 2 cho thấy điều gì"
    total4 = conn.execute("SELECT COUNT(*) FROM chunks WHERE source_id = ?", (ids[4],)).fetchone()[0]
    r = retrieve(conn, nid, q, mode="search", top_k=4, retrievers=[LexicalRetriever()], neighbors=1,
                 focus_tokens=200_000)
    part4 = [c for c in r.chunks if c.source_id == ids[4]]
    assert len(part4) == total4 and r.reason.startswith("Đọc trọn Phần 4 (KHẢO SÁT LẦN THỨ HAI)")
    assert [c.position for c in part4] == sorted(c.position for c in part4)  # theo thứ tự đọc
    assert len({c.chunk_id for c in r.chunks}) == len(r.chunks)               # không trùng đoạn
    # Tắt (focus_tokens=0): quay về cách tìm theo đoạn.
    r0 = retrieve(conn, nid, q, mode="search", top_k=4, retrievers=[LexicalRetriever()], focus_tokens=0)
    assert "Đọc trọn" not in r0.reason and len([c for c in r0.chunks if c.source_id == ids[4]]) < total4


def test_part_longer_than_budget_keeps_whole_named_chapter(report):
    conn, nid, ids = report
    cols = "c.id, c.source_id, c.position, c.heading, c.token_estimate"
    chapters = {h: (t, n) for h, t, n in conn.execute(
        "SELECT heading, SUM(token_estimate), COUNT(*) FROM chunks WHERE source_id = ? GROUP BY heading", (ids[4],))}
    named = "Chương 32 – Những điểm bất thường"
    budget = chapters[named][0] + 10  # chỉ vừa một chương
    target = focus.find_focus(conn, resolve_scope(conn, nid)[0], "khảo sát lần thứ hai, chương 32 ra sao")
    rows = focus.select_focus_chunks(conn, target, budget, {}, cols)
    got: dict[str, int] = {}
    for r in rows:
        got[r["heading"]] = got.get(r["heading"], 0) + 1
    # Phần dài hơn ngân sách: chương được gọi tên được ưu tiên và lấy TRỌN, không cắt nửa chương nào.
    assert got == {named: chapters[named][1]} and sum(r["token_estimate"] for r in rows) <= budget
    # Ngân sách đủ cả phần: lấy hết, theo thứ tự đọc.
    rows = focus.select_focus_chunks(conn, focus.Focus(source_ids=[ids[4]]), 10**6, {}, cols)
    assert len(rows) == sum(n for _, n in chapters.values())
    assert [r["position"] for r in rows] == sorted(r["position"] for r in rows)


def test_estimate_counts_focused_part(report):
    from app.chat.context import estimate
    from app.providers.model_info import ModelInfo

    conn, nid, ids = report
    info = ModelInfo(id="x:y", provider="x", model="y", label="Y", context_window=1_000_000)
    plain = estimate(conn, nid, info, "địa phương nào tốt nhất", "search")["estimated_input_tokens"]
    focused = estimate(conn, nid, info, "khảo sát lần thứ 2 ra sao", "search")["estimated_input_tokens"]
    assert focused > plain


# ------------------------------------------------------------------ các loại tài liệu khác


def test_legal_document_articles(client):
    law = ("**LUẬT MẪU**\n\n" + "".join(
        f"# Điều {n}. {name}\n\n" + ("Nội dung quy định chi tiết của điều này. " * 120) + "\n\n"
        for n, name in [(1, "Phạm vi điều chỉnh"), (2, "Đối tượng áp dụng"), (12, "Hiệu lực thi hành")]))
    conn, nid, ids = _notebook_with(client, "Luật", [("Luật mẫu", law)])
    try:
        scope = resolve_scope(conn, nid)[0]
        heads = lambda q: [h for _, h in focus.find_focus(conn, scope, q).sections]  # noqa: E731
        assert heads("Điều 12 quy định gì?") == heads("điều mười hai nói gì") == ["Điều 12. Hiệu lực thi hành"]
        assert heads("đối tượng áp dụng gồm những ai") == ["Điều 2. Đối tượng áp dụng"]
        assert heads("điều 1 và điều 2 khác nhau thế nào") == ["Điều 1. Phạm vi điều chỉnh", "Điều 2. Đối tượng áp dụng"]
        assert heads("luật này có hiệu lực khi nào") == []  # chỉ 2 âm tiết trùng: không đọc trọn
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


def test_english_textbook_chapters(client):
    book = ("**INTRODUCTION TO STATISTICS**\n\n" + "".join(
        f"# Chapter {n}: {name}\n\n" + ("The sample mean estimates the population mean. " * 150) + "\n\n"
        for n, name in [(1, "Descriptive Statistics"), (2, "Methods of Analysis"), (3, "Linear Regression Models")]))
    conn, nid, ids = _notebook_with(client, "Stats", [("Statistics book", book)])
    try:
        scope = resolve_scope(conn, nid)[0]
        f = focus.find_focus(conn, scope, "Summarize chapter two for me")
        assert [h for _, h in f.sections] == ["Chapter 2: Methods of Analysis"]
        assert [h for _, h in focus.find_focus(conn, scope, "explain the linear regression models").sections] == [
            "Chapter 3: Linear Regression Models"]
        r = retrieve(conn, nid, "Summarize chapter II", mode="search", top_k=2, retrievers=[LexicalRetriever()],
                     focus_tokens=100_000)
        total = conn.execute("SELECT COUNT(*) FROM chunks WHERE heading = 'Chapter 2: Methods of Analysis'").fetchone()[0]
        assert len([c for c in r.chunks if c.heading == "Chapter 2: Methods of Analysis"]) == total
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")
