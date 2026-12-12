"""Xử lý văn bản tiếng Việt cho tìm kiếm.

Hai dạng văn bản được đánh chỉ mục (xem migration 003):
- chunks.content  -> chunks_fts_exact: giữ dấu ("bán" khác "bàn") để xếp hạng chính xác.
- chunks.search_text -> chunks_fts:    bỏ dấu ("ban" khớp mọi biến thể) để không bỏ sót,
  khi người dùng gõ không dấu hoặc gõ sai dấu.
"""

from __future__ import annotations

import re
import unicodedata

# FTS5 "remove_diacritics 2" bỏ được dấu thanh/dấu mũ, nhưng "đ" là một chữ
# cái riêng (U+0111) chứ không phải "d" + dấu, nên phải tự đổi.
_D_MAP = str.maketrans({"đ": "d", "Đ": "D"})

# Dấu thanh tiếng Việt ở dạng tổ hợp (NFD): huyền, sắc, ngã, hỏi, nặng.
_TONES = "̣̀́̃̉"
_TONE_SET = frozenset(_TONES)
# Vần mà vị trí dấu thanh có hai cách viết: "hoà/hòa", "khoẻ/khỏe", "thuỷ/thủy".
_FLEX_RHYME = re.compile(r"(?:^|[^q])(oa|oe|uy)$")

_WORD = re.compile(r"\w+", re.UNICODE)

# Hư từ / từ để hỏi hay gặp trong câu hỏi, gần như không giúp tìm đúng đoạn.
# Chỉ bỏ khi câu hỏi còn từ khác (xem query_terms).
STOPWORDS = frozenset(
    """
    là của và các những có được cho với trong này đó kia thì mà một về từ để khi đã sẽ đang
    nào gì ai sao bao nhiêu hãy giúp tôi mình bạn em anh chị ơi ở theo như hay hoặc nhé ạ
    vậy thế cái rất lại cũng nữa chỉ thôi nhỉ à ừ vào ra lên xuống bị do nên vì nếu tại
    hỏi xin cho_biết
    the a an of and or to in on at for with by from is are was were be been this that these
    those it its as what which who whom how why when where do does did can could please
    tell me about
    """.split()
)


def normalize(text: str) -> str:
    """Chuẩn hoá NFC: văn bản copy từ PDF/Word hay dùng dạng tổ hợp (NFD)."""
    return unicodedata.normalize("NFC", text)


def to_search_text(text: str) -> str:
    """Văn bản cho chỉ mục không dấu (và để chuẩn hoá câu truy vấn tương ứng).

    NFKC gộp các ký tự "tương thích" về dạng thường: chữ ghép "ﬁ" -> "fi" (hay gặp
    trong PDF), chữ số toàn khổ "１２" -> "12"... rồi đổi đ -> d.
    """
    return unicodedata.normalize("NFKC", text).translate(_D_MAP)


def chunk_search_text(heading: str | None, content: str) -> str:
    """Giá trị cột chunks.search_text: kèm tiêu đề mục để tìm theo tên mục cũng ra."""
    if heading and heading not in content[: len(heading) + 20]:
        content = f"{heading}\n{content}"
    return to_search_text(content)


def has_diacritics(text: str) -> bool:
    """Câu có chữ tiếng Việt có dấu (hoặc đ) hay không."""
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.combining(ch) or ch in "đĐ":
            return True
    return False


def tone_variants(word: str) -> set[str]:
    """Các cách đặt dấu thanh tương đương của một âm tiết (kiểu cũ và kiểu mới).

    "hoà" -> {"hoà", "hòa"}; "thủy" -> {"thủy", "thuỷ"}; "hoàng" -> {"hoàng"}.
    """
    word = normalize(word)
    decomposed = unicodedata.normalize("NFD", word)
    tones = [ch for ch in decomposed if ch in _TONE_SET]
    if len(tones) != 1:
        return {word}
    base = normalize("".join(ch for ch in decomposed if ch not in _TONE_SET))
    if not _FLEX_RHYME.search(base.lower()):
        return {word}
    tone = tones[0]
    # Đặt dấu lên nguyên âm áp chót (kiểu cũ: hòa) hoặc nguyên âm cuối (kiểu mới: hoà).
    old_style = base[:-2] + base[-2] + tone + base[-1]
    new_style = base[:-1] + base[-1] + tone
    return {word, normalize(old_style), normalize(new_style)}


def tokenize(text: str) -> list[str]:
    """Tách từ (âm tiết) của câu truy vấn, đã chuẩn hoá NFC và viết thường."""
    return [m.group(0) for m in _WORD.finditer(normalize(text).lower())]


def query_terms(text: str) -> list[str]:
    """Các âm tiết có nghĩa trong câu hỏi, giữ thứ tự, bỏ hư từ (nếu còn từ khác)."""
    words = [w for w in tokenize(text) if w.replace("_", "")]
    content = [w for w in words if w not in STOPWORDS]
    return content or words
