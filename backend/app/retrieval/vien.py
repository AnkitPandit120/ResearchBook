"""Văn bản tiếng Việt / Anh / Pháp hay có chữ nước ngoài? - để chọn bản mô hình đọc hiểu chạy trên máy cho hợp.

Bản "Việt–Anh–Pháp" (bộ từ vựng đã cắt, scripts/prune_vocab.py) giữ mọi mảnh từ chỉ gồm các ký tự trong
allowed_chars() + mọi mảnh một ký tự. Văn bản chỉ gồm các ký tự đó cho vector GIỐNG HỆT bản đầy đủ ("đa ngôn ngữ");
văn bản có ký tự khác (chữ Hán, Kirin, chữ Latin có dấu của tiếng khác như ß ä ł ř...) vẫn đọc được nhưng kém hơn - nên
dùng bản đa ngôn ngữ. Module này KHÔNG import gì của app: scripts/prune_vocab.py dùng chung (hai bên luôn khớp).
Ghi chú: dấu thanh tiếng Việt ghép với phụ âm cũng thành chữ có sẵn trong Unicode (ñ ń ś ć ḍ...) nên đã thuộc bộ từ
gói đầu tiên - chữ ñ của tiếng Tây Ban Nha vì thế không bị coi là chữ nước ngoài.

Thế hệ (GEN) của bộ ký tự = thế hệ của gói npm researchbook-e5-vien: 1 = Việt–Anh (1.0.0), 2 = Việt–Anh–Pháp (1.1.0).
Thêm ký tự thì tăng thế hệ và phát hành bản gói mới: máy đang có bản cũ tự tải bản mới (local_embed.py) và chỉ đọc lại
các đoạn có ký tự vừa thêm (new_chars).
"""

from __future__ import annotations

import functools
import unicodedata

EXTRA = "▁“”‘’–—…•·°%€£¥§©®™×÷±≤≥≠≈→←↑↓∞√∑∏∫∂∆∇πμ²³¹½¼¾"
# Tiếng Pháp: à â é è ê ô ù đã có trong bộ chữ tiếng Việt; thêm æ ç ë î ï œ û ü ÿ (+ chữ hoa), ngoặc kép kiểu Pháp
# « » ‹ › và gạch nối ‐ ‑ (U+2010/2011, hay gặp trong văn bản dàn trang). Khoảng trắng không ngắt dòng trước : ; ? !
# (U+00A0, U+202F) là khoảng trắng: tokenizer đổi thành dấu cách, is_vien() đã bỏ qua mọi khoảng trắng.
FRENCH = "æçëîïœûüÿ«»‹›‐‑"  # i18n-ignore: bộ ký tự, không phải chữ hiển thị
# Thế hệ -> ký tự thêm vào (cộng dồn). "⁄" (U+2044): tokenizer đổi ½ ¼ ¾ thành "1⁄2"... (chuẩn hoá NFKC) - thiếu nó
# thì văn bản có ½ tách từ khác bản đầy đủ.
ADDED = {1: "", 2: FRENCH + "⁄"}
GEN = max(ADDED)
# Từ mức này trở lên thì coi nguồn là "có chữ nước ngoài" (gợi ý bản đa ngôn ngữ): >= 3% chữ cái và >= 40 chữ.
MIN_SHARE = 0.03
MIN_LETTERS = 40
SCAN_CHARS = 400_000   # chỉ đọc chừng này ký tự đầu mỗi nguồn (đủ để nhận ra, không chậm với sách dài)


def N_(text: str) -> str:  # noqa: N802 - như app.i18n.N_ (module này không import app): đánh dấu câu cần dịch
    return text


# (tiền tố tên Unicode, tên hiện cho người dùng). Tên tiếng Việt được LƯU (sources.lang_note) và so sánh: giữ nguyên,
# dịch lúc hiển thị bằng tr(). Đổi tên nào thì nguồn đã lưu tên cũ được tính lại (services/doclang.py).
LABELS = (
    ("HIRAGANA", N_("tiếng Nhật")), ("KATAKANA", N_("tiếng Nhật")), ("CJK", N_("chữ Hán (tiếng Trung / Nhật)")),
    ("HANGUL", N_("tiếng Hàn")), ("CYRILLIC", N_("chữ Kirin (tiếng Nga...)")), ("ARABIC", N_("tiếng Ả Rập")),
    ("THAI", N_("tiếng Thái")), ("DEVANAGARI", N_("tiếng Hindi")), ("GREEK", N_("tiếng Hy Lạp")),
    ("HEBREW", N_("tiếng Do Thái")), ("LATIN", N_("chữ Latin có dấu khác (Đức, Ba Lan, Séc...)")),
)
OTHER = N_("chữ nước ngoài")


@functools.cache
def allowed_chars(gen: int = GEN) -> frozenset[str]:
    """Ký tự của bộ Việt–Anh(–Pháp) ở thế hệ `gen` (mặc định: thế hệ hiện tại)."""
    tones = ["", "̀", "́", "̃", "̉", "̣"]
    vi = {unicodedata.normalize("NFC", b + t) for b in "aăâbcdđeêghiklmnoôơpqrstuưvxy" for t in tones}  # i18n-ignore
    added = set("".join(chars for g, chars in ADDED.items() if g <= gen))
    letters = {c for c in vi if len(c) == 1} | added    # phụ âm + dấu thanh không ghép được thành một ký tự: bỏ
    return frozenset(letters | {c.upper() for c in letters} | {chr(i) for i in range(0x20, 0x7F)} | set(EXTRA))


@functools.cache
def new_chars(old_gen: int, gen: int = GEN) -> frozenset[str]:
    """Ký tự có ở thế hệ `gen` mà thế hệ `old_gen` chưa có: chỉ văn bản chứa chúng mới tách từ khác giữa hai bản."""
    return allowed_chars(gen) - allowed_chars(old_gen)


def _normalize(text: str) -> str:
    # Tokenizer của e5 (XLM-R) chuẩn hoá văn bản kiểu NFKC trước khi tách từ (ﬁ -> fi, ½ -> 1⁄2, chữ toàn khổ -> ASCII,
    # khoảng trắng đặc biệt -> dấu cách): xét đúng các ký tự mà mô hình thấy. Đo 12/2026: trùng bộ chuẩn hoá của
    # tokenizer với mọi ký tự, trừ 17 ký hiệu Unicode mới hiếm gặp (chữ số kiểu đèn LED, dấu ～ toàn khổ...).
    return unicodedata.normalize("NFKC", text)


def is_vien(text: str, gen: int = GEN) -> bool:
    """Mọi ký tự (trừ khoảng trắng) đều thuộc bộ Việt–Anh(–Pháp): bản đã cắt cho vector giống hệt bản đầy đủ."""
    ok = allowed_chars(gen)
    return all(c in ok or c.isspace() for c in _normalize(text))


def changed_since(text: str, old_gen: int, gen: int = GEN) -> bool:
    """Bản thế hệ `old_gen` và bản thế hệ `gen` có thể tách từ văn bản này khác nhau (vector khác)? Chỉ khi văn bản có
    ký tự vừa thêm: mảnh từ bản mới giữ thêm đều chứa ít nhất một ký tự như vậy."""
    new = new_chars(old_gen, gen)
    return any(c in new for c in _normalize(text))


def labels() -> frozenset[str]:
    """Mọi tên có thể lưu ở sources.lang_note (bản hiện tại)."""
    return frozenset(label for _, label in LABELS) | {OTHER}


def foreign_script(text: str) -> str | None:
    """Tên chữ viết nước ngoài chính trong văn bản (vd. "tiếng Nhật"), None nếu (gần như) chỉ có Việt / Anh / Pháp."""
    ok = allowed_chars()
    letters = foreign = 0
    seen: dict[str, int] = {}
    for c in _normalize(text[:SCAN_CHARS]):
        if not c.isalpha():
            continue
        letters += 1
        if c in ok:
            continue
        foreign += 1
        name = unicodedata.name(c, "")
        for prefix, label in LABELS:
            if prefix in name:
                seen[label] = seen.get(label, 0) + 1
                break
    if foreign < MIN_LETTERS or foreign < letters * MIN_SHARE:
        return None
    if seen.get(N_("tiếng Nhật")):          # có kana -> tiếng Nhật (chữ Hán đi kèm cũng là tiếng Nhật)
        return N_("tiếng Nhật")
    return max(seen, key=seen.get) if seen else OTHER


__all__ = ["GEN", "allowed_chars", "changed_since", "foreign_script", "is_vien", "labels", "new_chars"]
