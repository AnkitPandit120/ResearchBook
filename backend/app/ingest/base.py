"""Kiểu dữ liệu chung và hàm làm sạch văn bản cho các bộ trích xuất."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


class IngestError(Exception):
    """Lỗi có thông báo tiếng Việt, hiển thị thẳng cho người dùng."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass
class ExtractedDoc:
    text: str
    title: str | None = None
    # [(vị trí ký tự bắt đầu, số trang)], tăng dần. None nếu nguồn không có trang.
    page_map: list[tuple[int, int]] | None = None
    page_count: int | None = None
    # Nhãn trang in trên tài liệu (PDF /PageLabels), vd. ["i", "ii", "1", "2"].
    # None khi trùng với số thứ tự trang (1, 2, 3...).
    page_labels: list[str] | None = None
    meta: dict = field(default_factory=dict)


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​‌‍⁠﻿­]")
_SPACES = re.compile(r"[ \t  -   　]+")
_SPACE_AROUND_NL = re.compile(r" *\n *")
_MANY_NL = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Chuẩn hoá văn bản trích xuất được.

    - NFC: PDF/Word hay dùng dạng tổ hợp (e + dấu rời), làm tìm kiếm sai.
    - Bỏ ký tự điều khiển, ký tự vô hình, gạch nối mềm.
    - Gộp khoảng trắng, tối đa 1 dòng trống liên tiếp.
    """
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = _SPACES.sub(" ", text)
    text = _SPACE_AROUND_NL.sub("\n", text)
    text = _MANY_NL.sub("\n\n", text)
    return text.strip()


def has_meaningful_text(text: str, min_letters: int = 20) -> bool:
    letters = 0
    for ch in text:
        if ch.isalnum():
            letters += 1
            if letters >= min_letters:
                return True
    return False
