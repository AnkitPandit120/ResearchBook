"""Chia văn bản nguồn thành các đoạn (chunk) để tìm kiếm và trích dẫn.

Nguyên tắc:
- Mỗi chunk là một lát cắt LIÊN TỤC của văn bản gốc: content == text[char_start:char_end].
  Nhờ vậy khi bấm trích dẫn có thể tô sáng đúng vị trí trong nguồn.
- Cắt theo ranh giới tự nhiên: đoạn văn -> câu -> dòng -> từ (chỉ khi bất khả kháng).
- Kích thước mục tiêu ~500-800 token, các chunk liền nhau chồng lấn 1-2 câu (~80 token)
  để ý không bị cắt đôi giữa hai chunk.
- Gặp tiêu đề mục (markdown "#") thì ưu tiên bắt đầu chunk mới; chunk ghi lại
  tiêu đề gần nhất để hiển thị và tìm kiếm.
- PDF: mỗi chunk lưu trang bắt đầu và trang kết thúc.

Số token chỉ là ước lượng (không dùng tokenizer thật để giữ nhẹ). Tiếng Việt
tốn token hơn tiếng Anh: mỗi âm tiết thường 1-2 token.
"""

from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass

TARGET_TOKENS = 650
MAX_TOKENS = 800
MIN_TOKENS = 500
OVERLAP_TOKENS = 80
# Gặp tiêu đề mới: nếu chunk hiện tại đã đủ dài chừng này thì cắt luôn.
HEADING_FLUSH_TOKENS = 150

_PARAGRAPH = re.compile(r"[^\n]+(?:\n[^\n]+)*")
# Dấu câu toàn khổ (tiếng Trung / Nhật: 。！？；) kết thúc câu mà không cần khoảng trắng phía sau.
_SENTENCE_END = re.compile(r"[.!?…]+[\"'”’»)\]]*\s+|[。！？；]+[”’」』）》]*|\n")
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7a3]")
_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_WORD = re.compile(r"\S+")


def estimate_tokens(text: str) -> int:
    """Ước lượng thô, hơi dư một chút để an toàn."""
    if not text:
        return 0
    words = len(text.split())
    # Chữ Hán / kana / Hangul: mỗi chữ ~1 token (văn bản không có dấu cách nên đếm theo từ sẽ thiếu nhiều).
    cjk = len(_HAN.findall(text))
    return max(1, math.ceil(max(len(text) / 4, words * 1.3, cjk * 1.1 + (len(text) - cjk) / 4)))


@dataclass
class Chunk:
    position: int
    char_start: int
    char_end: int
    content: str
    heading: str | None
    page: int | None
    page_end: int | None
    token_estimate: int


@dataclass
class _Unit:
    start: int
    end: int
    tokens: int
    heading: str | None  # tiêu đề mục mà đơn vị này thuộc về
    is_heading: bool


def _split_long(text: str, start: int, end: int, max_tokens: int) -> list[tuple[int, int]]:
    """Cắt một khoảng quá dài theo từ, mỗi mảnh <= max_tokens."""
    pieces: list[tuple[int, int]] = []
    piece_start: int | None = None
    piece_end = start
    for m in _WORD.finditer(text, start, end):
        if piece_start is None:
            piece_start = m.start()
        elif estimate_tokens(text[piece_start:m.end()]) > max_tokens:
            pieces.append((piece_start, piece_end))
            piece_start = m.start()
        piece_end = m.end()
        # Một "từ" khổng lồ (vd chuỗi base64): cắt cứng theo ký tự.
        while estimate_tokens(text[piece_start:piece_end]) > max_tokens and piece_end - piece_start > 1:
            cut = piece_start + max_tokens * 4
            if cut >= piece_end:
                break
            pieces.append((piece_start, cut))
            piece_start = cut
    if piece_start is not None:
        pieces.append((piece_start, piece_end))
    return pieces


def _sentences(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Các câu (khoảng ký tự, đã bỏ khoảng trắng hai đầu) trong text[start:end]."""
    spans = []
    pos = start
    for m in _SENTENCE_END.finditer(text, start, end):
        s, e = pos, m.end()
        pos = e
        _append_trimmed(text, s, e, spans)
    _append_trimmed(text, pos, end, spans)
    return spans


def _append_trimmed(text: str, s: int, e: int, out: list[tuple[int, int]]) -> None:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    if s < e:
        out.append((s, e))


def _units(text: str, max_tokens: int) -> list[_Unit]:
    units: list[_Unit] = []
    heading: str | None = None
    for para in _PARAGRAPH.finditer(text):
        p_start, p_end = para.start(), para.end()
        h = _HEADING.match(para.group(0)) if "\n" not in para.group(0) else None
        if h:
            heading = h.group(2).strip().strip("#").strip() or heading
            units.append(_Unit(p_start, p_end, estimate_tokens(para.group(0)), heading, True))
            continue
        for s, e in _sentences(text, p_start, p_end):
            tokens = estimate_tokens(text[s:e])
            if tokens <= max_tokens:
                units.append(_Unit(s, e, tokens, heading, False))
            else:
                for ps, pe in _split_long(text, s, e, max_tokens):
                    units.append(_Unit(ps, pe, estimate_tokens(text[ps:pe]), heading, False))
    return units


class _PageLookup:
    def __init__(self, page_map: list[tuple[int, int]] | None):
        self.offsets = [o for o, _ in page_map] if page_map else []
        self.pages = [p for _, p in page_map] if page_map else []

    def at(self, pos: int) -> int | None:
        if not self.offsets:
            return None
        i = bisect.bisect_right(self.offsets, pos) - 1
        return self.pages[max(i, 0)]


def chunk_text(
    text: str,
    page_map: list[tuple[int, int]] | None = None,
    *,
    target_tokens: int = TARGET_TOKENS,
    max_tokens: int = MAX_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[Chunk]:
    units = _units(text, max_tokens)
    if not units:
        return []
    pages = _PageLookup(page_map)
    chunks: list[Chunk] = []

    def span_tokens(i: int, j: int) -> int:
        # Ước lượng cho units[i..j] (dính liền, tính cả khoảng trắng giữa chúng).
        return estimate_tokens(text[units[i].start:units[j].end])

    i = 0
    n = len(units)
    while i < n:
        j = i
        while j + 1 < n:
            current = span_tokens(i, j)
            if current >= target_tokens:
                break  # đủ dài
            if units[j + 1].is_heading and current >= HEADING_FLUSH_TOKENS:
                break  # tiêu đề mới bắt đầu chunk mới
            if span_tokens(i, j + 1) > max_tokens:
                break
            j += 1
        # Không để chunk kết thúc bằng một dòng tiêu đề trơ trọi.
        while j > i and units[j].is_heading:
            j -= 1

        start, end = units[i].start, units[j].end
        # Tiêu đề của mục chứa đầu chunk; nếu đầu chunk chưa thuộc mục nào
        # thì lấy tiêu đề đầu tiên xuất hiện trong chunk.
        heading = units[i].heading or next((u.heading for u in units[i:j + 1] if u.heading), None)
        chunks.append(
            Chunk(
                position=len(chunks),
                char_start=start,
                char_end=end,
                content=text[start:end],
                heading=heading,
                page=pages.at(start),
                page_end=pages.at(end - 1),
                token_estimate=span_tokens(i, j),
            )
        )
        if j + 1 >= n:
            break

        # Chồng lấn: lùi lại vài câu cuối (không vượt overlap_tokens, không lùi
        # qua tiêu đề, và luôn tiến ít nhất 1 đơn vị).
        k = j + 1
        if not units[j + 1].is_heading:
            back = j
            while back > i and not units[back].is_heading:
                if span_tokens(back, j) > overlap_tokens:
                    break
                back -= 1
            k = back + 1 if back + 1 <= j else j + 1
            if span_tokens(k, j) > overlap_tokens:
                k = j + 1
        i = max(k, i + 1)
    return chunks
