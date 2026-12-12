"""Chuẩn hoá trích dẫn đã lưu khi trả về cho giao diện.

Trích dẫn được lưu kèm tin nhắn / ghi chú lúc trả lời. Sau đó nguồn có thể bị xoá hoặc
xử lý lại (chunk mới, id mới), nên mỗi lần đọc lại:

- Đoạn (chunk) còn tồn tại  -> cập nhật vị trí ký tự, trang, nhãn trang gốc, tên nguồn.
- Đoạn không còn nhưng nguồn còn và trích đoạn (quote) vẫn tìm thấy trong văn bản
                             -> trỏ lại đúng chỗ (sau khi xử lý lại nguồn).
- Không tìm lại được         -> BỎ trích dẫn (giao diện không hiện chip cho [n] đó).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterable, Sequence


def label_for(page: int | None, labels: Sequence[str] | None) -> str | None:
    """Số trang gốc (nhãn in trên trang) của trang thứ `page` (đếm từ 1)."""
    if page is None:
        return None
    if labels and 1 <= page <= len(labels):
        return labels[page - 1]
    return str(page)


def page_range_label(page: int | None, page_end: int | None, labels: Sequence[str] | None) -> str | None:
    first = label_for(page, labels)
    if first is None:
        return None
    last = label_for(page_end, labels) if page_end is not None else None
    return f"{first}–{last}" if last and last != first else first


def load_page_labels(conn: sqlite3.Connection, source_ids: Iterable[str]) -> dict[str, list[str]]:
    ids = list(dict.fromkeys(source_ids))
    if not ids:
        return {}
    rows = conn.execute(
        f"SELECT source_id, page_labels FROM source_contents"
        f" WHERE page_labels IS NOT NULL AND source_id IN ({','.join('?' for _ in ids)})",
        ids,
    ).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        try:
            value = json.loads(r["page_labels"])
        except ValueError:
            continue
        if isinstance(value, list):
            out[r["source_id"]] = [str(x) for x in value]
    return out


_WORD = re.compile(r"\S+")
_FMT_MARKS = re.compile(r"\*+|~~|</?u>")
_FMT_GAP = r"(?:\*+|~~|</?u>)*\s+(?:\*+|~~|</?u>)*"


def _relocate(conn: sqlite3.Connection, c: dict) -> sqlite3.Row | None:
    """Tìm lại đoạn theo trích đoạn khi chunk cũ đã bị thay (nguồn được xử lý lại)."""
    words = (c.get("quote") or "").rstrip("…").split()[:12]
    if len(words) < 4:
        return None
    row = conn.execute("SELECT text FROM source_contents WHERE source_id = ?", (c["source_id"],)).fetchone()
    if row is None:
        return None
    # Khớp theo từng từ, bỏ qua khác biệt về khoảng trắng / xuống dòng và dấu định dạng Markdown
    # (nguồn Word xử lý lại có thêm **đậm**, *nghiêng*, <u>gạch chân</u> quanh chữ).
    words = [_FMT_MARKS.sub("", w) for w in words]
    words = [w for w in words if w]
    if len(words) < 4:
        return None
    pattern = _FMT_GAP.join(re.escape(w) for w in words)
    m = re.search(pattern, row["text"])
    if m is None:
        return None
    pos = m.start()
    return conn.execute(
        "SELECT id, char_start, char_end, page, page_end FROM chunks"
        " WHERE source_id = ? AND char_start <= ? AND char_end > ? ORDER BY position LIMIT 1",
        (c["source_id"], pos, pos),
    ).fetchone()


def refresh_citations(conn: sqlite3.Connection, citations: list[dict] | None) -> list[dict] | None:
    """Trả về danh sách trích dẫn còn dùng được (đã cập nhật). None giữ nguyên là None."""
    if not citations:
        return citations
    valid = [c for c in citations if isinstance(c, dict) and "n" in c and "source_id" in c]
    chunk_ids = [c["chunk_id"] for c in valid if isinstance(c.get("chunk_id"), int)]
    chunks: dict[int, sqlite3.Row] = {}
    if chunk_ids:
        rows = conn.execute(
            f"SELECT c.id, c.source_id, c.char_start, c.char_end, c.page, c.page_end, s.title"
            f" FROM chunks c JOIN sources s ON s.id = c.source_id"
            f" WHERE c.id IN ({','.join('?' for _ in chunk_ids)})",
            chunk_ids,
        ).fetchall()
        chunks = {r["id"]: r for r in rows}
    source_ids = list(dict.fromkeys(c["source_id"] for c in valid))
    titles: dict[str, str] = {}
    if source_ids:
        rows = conn.execute(
            f"SELECT id, title FROM sources WHERE id IN ({','.join('?' for _ in source_ids)})",
            source_ids,
        ).fetchall()
        titles = {r["id"]: r["title"] for r in rows}
    labels = load_page_labels(conn, (c["source_id"] for c in valid))

    out: list[dict] = []
    for c in valid:
        row = chunks.get(c.get("chunk_id"))
        if row is None or row["source_id"] != c["source_id"]:
            if c["source_id"] not in titles:
                continue  # nguồn đã bị xoá
            row = _relocate(conn, c)
            if row is None:
                continue  # đoạn không còn: bỏ chip thay vì lỗi
        fixed = dict(c)
        fixed.update(
            chunk_id=row["id"],
            char_start=row["char_start"],
            char_end=row["char_end"],
            page=row["page"],
            page_end=row["page_end"],
            source_title=titles.get(c["source_id"], c.get("source_title")),
        )
        fixed["page_label"] = page_range_label(row["page"], row["page_end"], labels.get(c["source_id"]))
        out.append(fixed)
    return out


__all__ = ["label_for", "load_page_labels", "page_range_label", "refresh_citations"]
