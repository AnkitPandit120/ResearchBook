"""Truy xuất theo từ khoá bằng SQLite FTS5 (BM25), nhận biết dấu tiếng Việt.

Hai chỉ mục:
- chunks_fts_exact (giữ dấu)  -> "bán" chỉ khớp "bán": chính xác, dùng khi câu hỏi có dấu.
- chunks_fts       (bỏ dấu)   -> "ban" khớp bán/bàn/bạn: không bỏ sót khi người dùng
  gõ không dấu hoặc sai dấu.

Câu hỏi có dấu: điểm = 0.65 * exact + 0.35 * không dấu (đoạn đúng dấu xếp trên,
đoạn chỉ khớp khi bỏ dấu vẫn được giữ lại). Câu hỏi không dấu: chỉ dùng chỉ mục
không dấu. Mỗi danh sách được chuẩn hoá về 0..1 (chia cho điểm cao nhất) trước khi cộng.

Câu truy vấn FTS: OR của các âm tiết (bỏ hư từ), cộng thêm các cụm 2 âm tiết liền
nhau ("việt nam", "điện biên") để đoạn chứa đúng cụm từ được điểm cao hơn.
"""

from __future__ import annotations

import sqlite3

from ..services.vi_text import (
    STOPWORDS,
    has_diacritics,
    query_terms,
    to_search_text,
    tokenize,
    tone_variants,
)
from .base import Hit, Scope

EXACT_WEIGHT = 0.65
FOLDED_WEIGHT = 0.35
MAX_TERMS = 32       # câu hỏi rất dài (dán cả đoạn văn): chỉ lấy 32 âm tiết đầu
MAX_PHRASES = 16


def _quote(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def build_match(query: str, *, accent_sensitive: bool) -> str | None:
    """Tạo biểu thức MATCH cho FTS5, hoặc None nếu câu hỏi không có từ nào."""
    terms = list(dict.fromkeys(query_terms(query)))[:MAX_TERMS]
    if not terms:
        return None

    words = tokenize(query)
    phrases: list[str] = []
    for a, b in zip(words, words[1:]):
        if a in STOPWORDS or b in STOPWORDS:
            continue
        phrase = f"{a} {b}"
        if phrase not in phrases:
            phrases.append(phrase)
    phrases = phrases[:MAX_PHRASES]

    clauses: list[str] = []
    if accent_sensitive:
        for term in terms:
            variants = sorted(tone_variants(term))  # "hoà" -> hoà OR hòa
            clauses.extend(_quote(v) for v in variants)
        clauses.extend(_quote(p) for p in phrases)
    else:
        # Chỉ mục không dấu: tokenizer tự bỏ dấu cho cả câu truy vấn; chỉ cần đ -> d.
        seen: set[str] = set()
        for item in [*terms, *phrases]:
            folded = to_search_text(item)
            if folded not in seen:
                seen.add(folded)
                clauses.append(_quote(folded))
    return " OR ".join(clauses)


def _run_fts(
    conn: sqlite3.Connection, table: str, match: str, scope: Scope, limit: int
) -> list[tuple[int, float]]:
    if not scope.source_ids:
        return []
    marks = ",".join("?" for _ in scope.source_ids)
    # table chỉ là một trong hai tên cố định bên dưới, không đến từ người dùng.
    sql = (
        f"SELECT f.rowid AS id, -bm25({table}) AS score"
        f" FROM {table} f JOIN chunks c ON c.id = f.rowid"
        f" WHERE {table} MATCH ? AND c.notebook_id = ? AND c.source_id IN ({marks})"
        f" ORDER BY bm25({table}) LIMIT ?"
    )
    try:
        rows = conn.execute(sql, (match, scope.notebook_id, *scope.source_ids, limit)).fetchall()
    except sqlite3.OperationalError:
        # Biểu thức MATCH lỗi cú pháp (không nên xảy ra vì mọi từ đều được đặt
        # trong ngoặc kép) -> coi như không có kết quả thay vì làm hỏng cả chat.
        return []
    return [(row[0], float(row[1])) for row in rows]


def _normalize(rows: list[tuple[int, float]]) -> dict[int, float]:
    if not rows:
        return {}
    top = max(score for _, score in rows)
    if top <= 0:
        # Mọi đoạn đều chứa từ khoá rất phổ biến (IDF ~ 0): coi như bằng nhau.
        return {cid: 1.0 for cid, _ in rows}
    return {cid: max(score, 0.0) / top for cid, score in rows}


class LexicalRetriever:
    name = "fts"

    def search(
        self, conn: sqlite3.Connection, query: str, scope: Scope, limit: int
    ) -> list[Hit]:
        from .focus import expand_ordinals

        query = expand_ordinals(query)  # "tuần thứ 3" cũng tìm "tuần thứ ba"
        accented = has_diacritics(query)
        candidates = max(limit * 4, 40)

        folded_match = build_match(query, accent_sensitive=False)
        if folded_match is None:
            return []
        folded = _normalize(_run_fts(conn, "chunks_fts", folded_match, scope, candidates))

        exact: dict[int, float] = {}
        if accented:
            exact_match = build_match(query, accent_sensitive=True)
            if exact_match:
                exact = _normalize(_run_fts(conn, "chunks_fts_exact", exact_match, scope, candidates))

        hits: list[Hit] = []
        for cid in folded.keys() | exact.keys():
            f = folded.get(cid, 0.0)
            if accented:
                e = exact.get(cid, 0.0)
                score = EXACT_WEIGHT * e + FOLDED_WEIGHT * f
                details = {"exact": round(e, 4), "folded": round(f, 4)}
            else:
                score = f
                details = {"folded": round(f, 4)}
            hits.append(Hit(chunk_id=cid, score=score, details=details))
        hits.sort(key=lambda h: (-h.score, h.chunk_id))
        return hits[:limit]
