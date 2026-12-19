"""Đoán ngôn ngữ (Việt / Anh / Pháp) của câu hỏi hoặc tài liệu, và ngôn ngữ trả lời của notebook.

Nhanh, không cần thư viện, không gọi AI: đếm chữ có dấu chỉ tiếng Việt / chỉ tiếng Pháp mới có, cộng các hư từ hay gặp
của từng tiếng (so trên chữ đã bỏ dấu, nên câu gõ không dấu như "chuong 3 noi gi" vẫn nhận ra tiếng Việt).

Ngôn ngữ trả lời (notebooks.answer_lang, menu Tuỳ chỉnh → Ngôn ngữ trả lời):
- "auto" (Mặc định): theo ngôn ngữ của câu hỏi; Studio (không có câu hỏi) theo ngôn ngữ chính của tài liệu.
- "vi" / "en" / "fr": luôn trả lời bằng ngôn ngữ đó, dù hỏi bằng tiếng nào hay tài liệu viết bằng tiếng nào.
"""

# i18n-ignore-file: hư từ / tên ngôn ngữ dùng để nhận diện và để viết prompt cho AI, không hiện lên giao diện.

from __future__ import annotations

import re
import sqlite3
import unicodedata

LANGS = ("vi", "en", "fr")
ANSWER_LANGS = ("auto", *LANGS)
# Tên ngôn ngữ trong prompt (prompt viết bằng tiếng Việt) và tên tự gọi (để AI không nhầm).
PROMPT_NAMES = {"vi": "tiếng Việt", "en": "tiếng Anh (English)", "fr": "tiếng Pháp (français)"}
NATIVE_NAMES = {"vi": "Tiếng Việt", "en": "English", "fr": "Français"}

DOC_SAMPLE_CHARS = 20_000   # đọc chừng này ký tự đầu nguồn để đoán ngôn ngữ (đủ, không chậm với sách dài)
DOC_MAJORITY = 0.6          # một ngôn ngữ chiếm >= 60% số ký tự các nguồn thì là ngôn ngữ chính của notebook

_FR_LETTERS = set("àâæçéèêëîïôœùûüÿ")
# Chữ có dấu CHỈ tiếng Việt mới có (ă đ ơ ư, dấu hỏi, dấu nặng, dấu ngã trên e i u y, dấu kép như ấ ặ ở...): điểm mạnh.
# Chữ có dấu tiếng Việt dùng chung với tiếng khác (á í ó ú ý ì ò ã õ - Tây Ban Nha, Bồ Đào Nha, Ý...): điểm nhẹ.
_VI_ALL = {
    c
    for base in "aăâeêioôơuưy"
    for tone in ("", "\u0300", "\u0301", "\u0303", "\u0309", "\u0323")
    if (c := unicodedata.normalize("NFC", base + tone)) not in _FR_LETTERS and not c.isascii()
} | {"đ"}
_VI_SHARED = set("áíóúýìòỳãõ")
_VI_MARKS = _VI_ALL - _VI_SHARED
_FR_MARKS = {"ç", "œ", "æ", "ë", "î", "ï", "û", "ü", "ÿ", "«", "»"}
# Dấu hiệu tiếng Tây Ban Nha / Bồ Đào Nha (hay bị nhầm với tiếng Pháp vì chung "de", "que"...): nhóm "khác".
_OTHER_MARKS = {"ñ", "¿", "¡", "ã", "õ"}

# Hư từ hay gặp (đã bỏ dấu, viết thường). Từ trùng giữa các tiếng (vd. "la", "the", "de") chỉ được nửa điểm.
_WORDS = {
    "vi": set(
        "la cua va cac nhung co duoc cho voi trong nay khong gi nao sao bao nhieu nhu the thi mot ve den tu de khi "
        "da se dang nguoi chuong phan tom tat noi ai o ra len cung rat lai hay hoac neu vi tai giup toi minh ban "
        "hoi xin biet chi tiet y nghia nhan vat chu de bai muc dieu giai thich liet ke so sanh phan tich danh gia "
        "nhung gi bao gio o dau".split()),
    "en": set(
        "the and of to is are was were what how why which who whom does do did in on with for this that these those "
        "about can could you your please tell me my it its be been have has an from by as at or not there their they "
        "he she we will would should when where explain summarize summary chapter list give".split()),
    "fr": set(
        "le la les des du de un une et est sont que qui quoi quel quelle quels quelles comment pourquoi dans pour "
        "avec sur ce cette ces au aux il elle ils elles je vous nous pas plus ou mais donc par son sa ses leur leurs "
        "mon ma mes se ne en y ete etre avoir ont etait c qu l j parle resume resumer chapitre expliquer "
        "personnage personnages livre".split()),
    # Tây Ban Nha / Bồ Đào Nha: không phải ngôn ngữ trả lời, chỉ để khỏi nhận nhầm thành tiếng Pháp.
    "xx": set(
        "el los las del por con una es lo al como pero muy esta este estos esa ese um uma os da dos das em na nao "
        "sao mais trata cual cuales donde porque".split()),
}
_COUNTS: dict[str, int] = {}
for _lang, _ws in _WORDS.items():
    for _w in _ws:
        _COUNTS[_w] = _COUNTS.get(_w, 0) + 1

_TOKEN = re.compile(r"\w+", re.UNICODE)


def _fold(word: str) -> str:
    word = unicodedata.normalize("NFD", word.replace("đ", "d"))
    return "".join(ch for ch in word if not unicodedata.combining(ch))


def scores(text: str) -> dict[str, float]:
    """Điểm của từng ngôn ngữ cho một đoạn văn bản (càng cao càng giống; "xx" = Tây Ban Nha / Bồ Đào Nha)."""
    out = {lang: 0.0 for lang in _WORDS}
    text = unicodedata.normalize("NFC", text.lower())
    for ch in text:
        if ch in _OTHER_MARKS:
            out["xx"] += 1.5
        elif ch in _VI_MARKS:
            out["vi"] += 1.5
        elif ch in _VI_SHARED:
            out["vi"] += 0.3
        elif ch in _FR_MARKS:
            out["fr"] += 1.5
    for tok in _TOKEN.findall(text):
        w = _fold(tok)
        n = _COUNTS.get(w)
        if not n:
            continue
        for lang, words in _WORDS.items():
            if w in words:
                out[lang] += 1.0 / n
    return out


def detect(text: str | None, *, min_score: float = 1.5) -> str | None:
    """"vi" / "en" / "fr", hoặc None khi quá ngắn / không rõ / là ngôn ngữ khác."""
    if not text or not text.strip():
        return None
    s = scores(text)
    ranked = sorted(s.items(), key=lambda kv: -kv[1])
    (best, top), (_, second) = ranked[0], ranked[1]
    if best not in LANGS or top < min_score or top < second * 1.4:
        return None
    return best


def detect_doc(text: str | None) -> str:
    """Ngôn ngữ chính của một tài liệu: "vi" / "en" / "fr", "" = ngôn ngữ khác hoặc không rõ (giá trị sources.doc_lang)."""
    if not text:
        return ""
    sample = text[:DOC_SAMPLE_CHARS]
    s = scores(sample)
    words = max(len(_TOKEN.findall(sample)), 1)
    best = max(s, key=s.get)
    # Tài liệu thật có hư từ dày đặc (~20-40% số từ); dưới 5% là ngôn ngữ khác (Trung, Nhật, Tây Ban Nha...).
    if s[best] < max(3.0, words * 0.05):
        return ""
    second = max(v for k, v in s.items() if k != best)
    return best if best in LANGS and s[best] >= second * 1.4 else ""


# ------------------------------------------------------------------ notebook

def notebook_answer_lang(conn: sqlite3.Connection, notebook_id: str) -> str:
    """Thiết lập "Ngôn ngữ trả lời" của notebook: auto / vi / en / fr."""
    row = conn.execute("SELECT answer_lang FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    value = row[0] if row else None
    return value if value in ANSWER_LANGS else "auto"


def _backfill(conn: sqlite3.Connection, notebook_id: str) -> None:
    rows = conn.execute("SELECT id FROM sources WHERE notebook_id = ? AND status = 'ready' AND doc_lang IS NULL",
                        (notebook_id,)).fetchall()
    for (sid,) in rows:
        row = conn.execute("SELECT substr(text, 1, ?) FROM source_contents WHERE source_id = ?",
                           (DOC_SAMPLE_CHARS, sid)).fetchone()
        with conn:
            conn.execute("UPDATE sources SET doc_lang = ? WHERE id = ?", (detect_doc(row[0] if row else ""), sid))


def notebook_doc_lang(conn: sqlite3.Connection, notebook_id: str) -> str | None:
    """Ngôn ngữ chính của các nguồn đang bật (vi / en / fr), None khi trộn nhiều tiếng hoặc chưa có nguồn."""
    _backfill(conn, notebook_id)
    weight: dict[str, int] = {}
    total = 0
    for lang, chars in conn.execute(
            "SELECT doc_lang, COALESCE(char_count, 0) FROM sources"
            " WHERE notebook_id = ? AND status = 'ready' AND enabled = 1", (notebook_id,)):
        total += chars
        if lang:
            weight[lang] = weight.get(lang, 0) + chars
    if not total or not weight:
        return None
    best = max(weight, key=weight.get)
    return best if weight[best] >= total * DOC_MAJORITY else None


def effective_lang(setting: str | None, question: str | None = None, doc_lang: str | None = None) -> str | None:
    """Ngôn ngữ thực sự dùng cho một câu trả lời / một kết quả Studio.

    Thiết lập cố định -> ngôn ngữ đó. "auto" -> ngôn ngữ của câu hỏi; không có câu hỏi (Studio) hoặc không đoán được
    -> ngôn ngữ chính của tài liệu; vẫn không rõ -> None (để AI tự theo ngôn ngữ của câu hỏi / tài liệu).
    """
    if setting in LANGS:
        return setting
    return detect(question) or doc_lang or None


__all__ = ["ANSWER_LANGS", "LANGS", "NATIVE_NAMES", "PROMPT_NAMES", "detect", "detect_doc", "effective_lang",
           "notebook_answer_lang", "notebook_doc_lang", "scores"]
