"""Văn bản tiếng Việt / tiếng Anh hay có chữ nước ngoài? - để chọn bản mô hình đọc hiểu chạy trên máy cho hợp.

Bản "Việt–Anh" (bộ từ vựng đã cắt, scripts/prune_vocab.py) giữ mọi mảnh từ chỉ gồm các ký tự trong ALLOWED + mọi mảnh
một ký tự. Văn bản chỉ gồm ký tự trong ALLOWED cho vector GIỐNG HỆT bản đầy đủ ("đa ngôn ngữ"); văn bản có ký tự khác
(chữ Hán, Kirin, chữ Latin có dấu không thuộc tiếng Việt như ü ß ç...) vẫn đọc được nhưng kém hơn - nên dùng bản đa
ngôn ngữ. Module này KHÔNG import gì của app: scripts/prune_vocab.py dùng chung (hai bên luôn khớp).
"""

from __future__ import annotations

import functools
import unicodedata

EXTRA = "▁“”‘’–—…•·°%€£¥§©®™×÷±≤≥≠≈→←↑↓∞√∑∏∫∂∆∇πμ²³¹½¼¾"
# Từ mức này trở lên thì coi nguồn là "có chữ nước ngoài" (gợi ý bản đa ngôn ngữ): >= 3% chữ cái và >= 40 chữ.
MIN_SHARE = 0.03
MIN_LETTERS = 40
SCAN_CHARS = 400_000   # chỉ đọc chừng này ký tự đầu mỗi nguồn (đủ để nhận ra, không chậm với sách dài)

LABELS = (                      # (tiền tố tên Unicode, tên hiện cho người dùng)
    ("HIRAGANA", "tiếng Nhật"), ("KATAKANA", "tiếng Nhật"), ("CJK", "chữ Hán (tiếng Trung / Nhật)"),
    ("HANGUL", "tiếng Hàn"), ("CYRILLIC", "chữ Kirin (tiếng Nga...)"), ("ARABIC", "tiếng Ả Rập"),
    ("THAI", "tiếng Thái"), ("DEVANAGARI", "tiếng Hindi"), ("GREEK", "tiếng Hy Lạp"), ("HEBREW", "tiếng Do Thái"),
    ("LATIN", "chữ Latin có dấu khác tiếng Việt (Đức, Pháp...)"),
)


@functools.lru_cache(maxsize=1)
def allowed_chars() -> frozenset[str]:
    tones = ["", "̀", "́", "̃", "̉", "̣"]
    vi = {unicodedata.normalize("NFC", b + t) for b in "aăâbcdđeêghiklmnoôơpqrstuưvxy" for t in tones}
    vi |= {c.upper() for c in vi}
    return frozenset(vi | set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
                     | {chr(i) for i in range(0x20, 0x7F)} | set(EXTRA))


def is_vien(text: str) -> bool:
    """Mọi ký tự (trừ khoảng trắng) đều thuộc bộ Việt–Anh: bản Việt–Anh cho vector giống hệt bản đầy đủ."""
    ok = allowed_chars()
    return all(c in ok or c.isspace() for c in unicodedata.normalize("NFC", text))


def foreign_script(text: str) -> str | None:
    """Tên chữ viết nước ngoài chính trong văn bản (vd. "tiếng Nhật"), None nếu (gần như) chỉ có Việt / Anh."""
    ok = allowed_chars()
    letters = foreign = 0
    seen: dict[str, int] = {}
    for c in unicodedata.normalize("NFC", text[:SCAN_CHARS]):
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
    if seen.get("tiếng Nhật"):          # có kana -> tiếng Nhật (chữ Hán đi kèm cũng là tiếng Nhật)
        return "tiếng Nhật"
    return max(seen, key=seen.get) if seen else "chữ nước ngoài"


__all__ = ["allowed_chars", "foreign_script", "is_vien"]
