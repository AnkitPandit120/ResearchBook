"""Tìm các trích dẫn [n] trong câu trả lời và ánh xạ về đoạn nguồn thật."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .citation_check import page_range_label
from .prompts import SourceRef

# [1], [2][3], [1, 2], [1-3], [1–3]. Không bắt [link](url) của Markdown hay [^1].
_CITE = re.compile(r"\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()")
_PART = re.compile(r"(\d{1,3})\s*[-–]\s*(\d{1,3})|(\d{1,3})")
MAX_RANGE = 20
QUOTE_CHARS = 300


def cited_numbers(text: str, max_n: int) -> list[int]:
    """Các số [n] hợp lệ (1..max_n) theo thứ tự xuất hiện lần đầu."""
    seen: dict[int, None] = {}
    for m in _CITE.finditer(text):
        for part in _PART.finditer(m.group(1)):
            if part.group(3):
                nums = [int(part.group(3))]
            else:
                a, b = int(part.group(1)), int(part.group(2))
                nums = list(range(a, b + 1)) if 0 < b - a <= MAX_RANGE else [a, b]
            for n in nums:
                if 1 <= n <= max_n:
                    seen.setdefault(n, None)
    return list(seen)


def make_quote(content: str, limit: int = QUOTE_CHARS) -> str:
    text = " ".join(content.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + "…"


def citation_dict(ref: SourceRef, labels: Sequence[str] | None = None) -> dict:
    c = ref.chunk
    return {
        "n": ref.n,
        "chunk_id": c.chunk_id,
        "source_id": c.source_id,
        "source_title": c.source_title,
        "source_type": c.source_type,
        "page": c.page,
        "page_end": c.page_end,
        "page_label": page_range_label(c.page, c.page_end, labels),
        "heading": c.heading,
        "char_start": c.char_start,
        "char_end": c.char_end,
        "quote": make_quote(c.content),
    }


def map_citations(
    answer: str, refs: Sequence[SourceRef], page_labels: dict[str, list[str]] | None = None
) -> tuple[list[dict], list[int]]:
    """Trả về (citations được dùng - theo thứ tự xuất hiện, các số [n] không hợp lệ)."""
    by_n = {r.n: r for r in refs}
    used = cited_numbers(answer, max_n=len(refs))
    labels = page_labels or {}
    citations = [citation_dict(by_n[n], labels.get(by_n[n].chunk.source_id)) for n in used]
    invalid = sorted(
        {int(p) for m in _CITE.finditer(answer) for p in re.findall(r"\d{1,3}", m.group(1))}
        - set(by_n)
    )
    return citations, invalid
