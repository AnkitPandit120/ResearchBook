"""Truy xuất theo từ khoá bằng SQLite FTS5 (BM25), nhận biết dấu tiếng Việt (và dấu tiếng Pháp).

Hai chỉ mục:
- chunks_fts_exact (giữ dấu)  -> "bán" chỉ khớp "bán": chính xác, dùng khi câu hỏi có dấu.
- chunks_fts       (bỏ dấu)   -> "ban" khớp bán/bàn/bạn: không bỏ sót khi người dùng
  gõ không dấu hoặc sai dấu ("eleve" khớp "élève", "coeur" khớp "cœur").

Câu hỏi có dấu: điểm = 0.65 * exact + 0.35 * không dấu (đoạn đúng dấu xếp trên,
đoạn chỉ khớp khi bỏ dấu vẫn được giữ lại). Câu hỏi không dấu: chỉ dùng chỉ mục
không dấu. Mỗi danh sách được chuẩn hoá về 0..1 (chia cho điểm cao nhất) trước khi cộng.

Câu truy vấn FTS: OR của các âm tiết / từ (bỏ hư từ theo ngôn ngữ của câu hỏi), cộng thêm các cụm 2 từ liền
nhau ("việt nam", "điện biên", "food chain") để đoạn chứa đúng cụm từ được điểm cao hơn. Câu hỏi tiếng Anh / Pháp
tìm thêm dạng số ít / số nhiều của từng từ ("policy" -> policies, "tarif social" -> tarifs, sociaux) và các
cách viết khác của nhãn chương / phần ("chapter 3" -> "chapter three", "chapter iii"; "3e partie" ->
"troisième partie").

Tiếng Tây Ban Nha: như tiếng Anh / Pháp (hư từ riêng, "luz" -> luces, "canción" -> canciones, "capítulo 3" ->
"capítulo tres", "tercer capítulo"). Tiếng Trung: chỉ mục không dấu tách mỗi chữ Hán thành một từ (vi_text.split_han,
migration 025); mỗi cụm của câu hỏi (giữa các hư từ 的 / 是 / 什么...) được tìm như một cụm liền nhau ("光 合 作 用")
cộng các cặp hai chữ liền nhau của nó ("光 合", "合 作", "作 用"), "第3章" tìm thêm "第三章". Tiếng Đức: như tiếng Anh /
Pháp (hư từ riêng, "Zelle" -> Zellen, "Stadt" -> Städte, "Buch" -> Bücher, "Vertrag" -> Vertrags, "Mueller" -> Müller;
chỉ mục không dấu đổi ß -> ss nên "Strasse" khớp "Straße", migration 031; "Kapitel 3" -> "Kapitel drei", "drittes
Kapitel", "3. Kapitel").

Từ tiếng Anh / Pháp / Tây Ban Nha / Đức KHÔNG có trong tài liệu nào của notebook (gõ sai chính tả "inspecter",
"protectionisme", "Mitochondiren"; dạng khác hẳn "arrive" / arrived, "herite" / hérita, "grow" / growth): tìm trong từ
vựng của chỉ mục những từ gần nhất -
cùng gốc (tiền tố) hoặc sai khác 1 chữ (2 chữ với từ dài) - rồi tìm thêm các từ ấy. Chỉ chạy khi thiếu từ, nên câu
hỏi gõ đúng không chậm đi; tiếng Việt không áp dụng (âm tiết ngắn, sai một chữ thành từ khác).
"""

# i18n-ignore-file: chỉ có chữ cái / cú pháp FTS dùng để tìm kiếm (œ, æ...), không phải chữ giao diện.

from __future__ import annotations

import sqlite3

from ..services.vi_text import (
    fold_term,
    han_bigrams,
    has_diacritics,
    is_han,
    looks_vietnamese,
    query_lang,
    query_terms,
    stopwords,
    to_search_text,
    tokenize,
    tone_variants,
    word_variants,
)
from .base import Hit, Scope

EXACT_WEIGHT = 0.65
FOLDED_WEIGHT = 0.35
MAX_TERMS = 32       # câu hỏi rất dài (dán cả đoạn văn): chỉ lấy 32 âm tiết đầu
MAX_PHRASES = 16
MAX_VARIANTS = 32    # dạng khác của từ (số ít / số nhiều, viết tắt) thêm vào; câu hỏi dài: chỉ các từ đầu
MAX_HAN_BIGRAMS = 48  # cặp hai chữ của các cụm chữ Hán (tính riêng: câu hỏi tiếng Trung 20 chữ đã có ~15 cặp)
MAX_EXTRA = 16       # cách viết khác của nhãn chương / phần
# Từ không có trong notebook: chỉ xét từ dài >= 4 chữ, tối đa 4 từ mỗi câu hỏi, mỗi từ thêm tối đa 2 từ gần nhất.
RESCUE_MIN_LEN = 4
RESCUE_MAX_WORDS = 4
RESCUE_PER_WORD = 2
RESCUE_CHECKS = 6    # số ứng viên được kiểm tra có trong notebook không (mỗi lần một truy vấn FTS nhỏ)
_TOP = "\U0010ffff"  # cận trên khi lọc từ vựng theo tiền tố (so sánh nhị phân UTF-8)


def _quote(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def _ligature_variants(word: str) -> set[str]:
    """Chỉ mục giữ dấu không tách chữ ghép: "cœur" cũng tìm "coeur" và ngược lại."""
    out = set()
    if "œ" in word or "æ" in word:
        out.add(word.replace("œ", "oe").replace("æ", "ae"))
    if "oe" in word:
        out.add(word.replace("oe", "œ"))
    return out


def build_match(query: str, *, accent_sensitive: bool, lang: str | None = "auto",
                extra_phrases: list[str] | tuple[str, ...] = (),
                extra_terms: list[str] | tuple[str, ...] = ()) -> str | None:
    """Tạo biểu thức MATCH cho FTS5, hoặc None nếu câu hỏi không có từ nào.

    lang: ngôn ngữ của câu hỏi ("auto" = tự đoán); extra_phrases: cụm tìm thêm (chỉ tính như cụm, không tách từ);
    extra_terms: từ tìm thêm (từ gần nhất của từ không có trong notebook, xem _rescue)."""
    if lang == "auto":
        lang = query_lang(query)
    terms = list(dict.fromkeys(query_terms(query, lang)))[:MAX_TERMS]
    if not terms:
        return None

    stop = stopwords(lang)
    words = tokenize(query)
    phrases: list[str] = []
    for a, b in zip(words, words[1:]):
        if a in stop or b in stop or "'" in a or "'" in b:
            continue
        phrase = f"{a} {b}"
        if phrase not in phrases:
            phrases.append(phrase)
    phrases = phrases[:MAX_PHRASES]

    variants: list[str] = []
    bigrams: list[str] = []
    for term in terms:
        if is_han(term):
            bigrams += [b for b in han_bigrams(term) if b not in bigrams and b not in terms]
            continue
        for v in sorted(word_variants(term, lang)):
            if v not in variants and v not in terms:
                variants.append(v)
    variants = variants[:MAX_VARIANTS] + bigrams[:MAX_HAN_BIGRAMS] + [t for t in extra_terms if t not in terms]
    extra = [p for p in dict.fromkeys(" ".join(tokenize(x)) for x in extra_phrases) if p][:MAX_EXTRA]

    clauses: list[str] = []
    if accent_sensitive:
        for term in [*terms, *variants]:
            forms = tone_variants(term) | _ligature_variants(term)  # "hoà" -> hoà OR hòa; "cœur" -> + coeur
            clauses.extend(_quote(v) for v in sorted(forms))
        clauses.extend(_quote(p) for p in [*phrases, *extra])
    else:
        # Chỉ mục không dấu: tokenizer tự bỏ dấu cho cả câu truy vấn; chỉ cần đ -> d, œ -> oe, ß -> ss. Hai dạng chỉ
        # khác dấu ("mietverträge" / "mietvertrage") là cùng một từ ở đây: chỉ tìm một lần, không tính điểm hai lần.
        seen: set[str] = set()
        for item in [*terms, *variants, *phrases, *extra]:
            key = fold_term(item)
            if key not in seen:
                seen.add(key)
                clauses.append(_quote(to_search_text(item)))
    return " OR ".join(dict.fromkeys(clauses))

# ------------------------------------------------------------------ từ không có trong notebook


def _in_scope(conn: sqlite3.Connection, scope: Scope, folded: str) -> bool:
    """Từ (đã bỏ dấu) có xuất hiện trong các nguồn đang tìm không."""
    marks = ",".join("?" for _ in scope.source_ids)
    # CROSS JOIN: bắt SQLite đi từ chỉ mục FTS trước (với LIMIT 1 nó hay chọn quét mọi đoạn của notebook: chậm ~50 lần).
    sql = (f"SELECT 1 FROM chunks_fts f CROSS JOIN chunks c ON c.id = f.rowid WHERE chunks_fts MATCH ?"
           f" AND c.notebook_id = ? AND c.source_id IN ({marks}) LIMIT 1")
    try:
        return conn.execute(sql, (_quote(folded), scope.notebook_id, *scope.source_ids)).fetchone() is not None
    except sqlite3.OperationalError:
        return True  # không kiểm tra được: coi như có, không đoán


def _distance(a: str, b: str, limit: int) -> int:
    """Khoảng cách sửa (thêm / bớt / thay / đổi chỗ hai chữ liền nhau) giữa a và b; > limit thì trả limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _rescue(conn: sqlite3.Connection, scope: Scope, terms: list[str], lang: str | None) -> list[str]:
    """Từ tiếng Anh / Pháp / Tây Ban Nha / Đức của câu hỏi không có trong notebook (kể cả dạng số ít / số nhiều): thay
    bằng các từ gần nhất trong từ vựng của chỉ mục - cùng gốc ("arrive" -> arrived, "herite" -> herita, "grow" ->
    growth, "Fahrrad" -> fahrradweg) hoặc sai khác 1 chữ - 2 chữ với từ >= 10 chữ ("inspecter" -> inspector,
    "protectionisme" -> protectionnisme, "Mitochondiren" -> mitochondrien)."""
    if lang == "vi" or not scope.source_ids:
        return []
    words = []
    for term in terms:
        f = fold_term(term)
        if len(f) >= RESCUE_MIN_LEN and f.isascii() and f.isalpha() and (
                lang in ("en", "fr", "es", "de") or not looks_vietnamese(f)):
            words.append((term, f))
    out: list[str] = []
    vocab_ready = False
    for term, f in words[:RESCUE_MAX_WORDS * 2]:
        if len(out) >= RESCUE_MAX_WORDS * RESCUE_PER_WORD:
            break
        forms = {f} | {fold_term(v) for v in word_variants(term, lang)}
        if any(_in_scope(conn, scope, x) for x in sorted(forms)):
            continue
        if not vocab_ready:
            try:  # bảng ảo đọc từ vựng của chunks_fts (chỉ tồn tại trong kết nối này)
                conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.chunks_fts_vocab"
                             " USING fts5vocab(main, chunks_fts, row)")
            except sqlite3.Error:
                return out
            vocab_ready = True
        scored: dict[str, tuple[int, int, int]] = {}
        # cùng gốc: từ ngắn (<= 5 chữ) phải nằm nguyên trong từ kia ("grow" -> grows, growth; "short" không thành
        # "shores"); từ dài bỏ 2 chữ cuối ("arrive" -> arrived, "herite" -> herita). Dài hơn tối đa 3 chữ.
        stem = f if len(f) <= 5 else f[:-2]
        for cand, docs in conn.execute("SELECT term, doc FROM temp.chunks_fts_vocab WHERE term >= ? AND term < ?",
                                       (stem, stem + _TOP)):
            if cand != f and len(cand) <= len(f) + 3:
                d = _distance(f, cand, 3)
                if d <= 3:
                    scored[cand] = (d, 0, -docs)
        # sai chính tả (từ >= 6 chữ): cùng hai chữ đầu, sai 1 chữ (2 chữ với từ >= 10 chữ)
        limit = 2 if len(f) >= 10 else 1
        if len(f) >= 6:
            for cand, docs in conn.execute("SELECT term, doc FROM temp.chunks_fts_vocab WHERE term >= ? AND term < ?",
                                           (f[:2], f[:2] + _TOP)):
                if cand != f and cand not in scored and abs(len(cand) - len(f)) <= limit:
                    d = _distance(f, cand, limit)
                    if d <= limit:
                        scored[cand] = (d, 1, -docs)
        found = 0
        for cand in sorted(scored, key=lambda c: (scored[c], c))[:RESCUE_CHECKS]:
            if found >= RESCUE_PER_WORD:
                break
            if _in_scope(conn, scope, cand):
                out.append(cand)
                found += 1
    return out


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
        from .focus import expand_ordinals, label_variants

        lang = query_lang(query)
        extra = label_variants(query)  # "chapter 3" cũng tìm "chapter three", "chapter iii"
        query = expand_ordinals(query)  # "tuần thứ 3" cũng tìm "tuần thứ ba"
        accented = has_diacritics(query)
        candidates = max(limit * 4, 40)
        # từ không có trong notebook (gõ sai, dạng khác): thêm từ gần nhất trong từ vựng
        rescued = _rescue(conn, scope, list(dict.fromkeys(query_terms(query, lang)))[:MAX_TERMS], lang)

        folded_match = build_match(query, accent_sensitive=False, lang=lang, extra_phrases=extra,
                                   extra_terms=rescued)
        if folded_match is None:
            return []
        folded = _normalize(_run_fts(conn, "chunks_fts", folded_match, scope, candidates))

        exact: dict[int, float] = {}
        if accented:
            exact_match = build_match(query, accent_sensitive=True, lang=lang, extra_phrases=extra,
                                      extra_terms=rescued)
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
