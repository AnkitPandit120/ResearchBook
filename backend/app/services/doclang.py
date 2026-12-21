"""Nguồn nào có chữ nước ngoài (tiếng Nhật, Trung, Hàn, Nga, Đức...)? - để gợi ý bộ đọc hiểu Nâng cao đúng lúc.

Tính khi nguồn xử lý xong (ingestion: sources.lang_note = lang_note(...)); nguồn có từ trước bản 1.8.5 thì tính bù ở
đây, lần đầu cần. Nhãn đã lưu không còn trong retrieval/vien.py (đổi tên / đổi cách tính, vd. từ khi bộ Việt–Anh đọc
được cả tiếng Pháp: nhãn cũ "chữ Latin có dấu khác tiếng Việt (Đức, Pháp...)") thì cũng tính lại.

Tiếng Đức: chữ ä ö ß chỉ chiếm ~1% số chữ cái (ü đã có trong bộ Cơ bản vì tiếng Pháp dùng) - dưới ngưỡng "có chữ nước
ngoài" của vien.foreign_script, nhưng các từ có những chữ này vẫn bị bộ Cơ bản tách khác bản đầy đủ. Nên tài liệu mà
langdetect nhận là tiếng Đức (và có ä / ö / ß) được ghi nhãn riêng "tiếng Đức": gợi ý bộ Nâng cao như tài liệu tiếng
Trung / Nhật.
"""

from __future__ import annotations

import sqlite3

from ..i18n import N_
from ..retrieval.vien import LABELS, SCAN_CHARS, foreign_script, labels
from .langdetect import DOC_SAMPLE_CHARS, detect_doc

GERMAN = N_("tiếng Đức")
_LATIN = dict(LABELS)["LATIN"]
# Chữ tiếng Đức mà bộ Cơ bản không có (ẞ: ß viết hoa). Ít nhất chừng này chữ mới ghi nhãn (vài từ mượn lẻ tẻ thì thôi).
_DE_LETTERS = frozenset("äöÄÖßẞ")  # i18n-ignore: bảng chữ để nhận diện
MIN_DE_LETTERS = 10

def lang_note(text: str, doc_lang: str | None = None) -> str:
    """Nhãn lưu ở sources.lang_note: tên chữ / tiếng nước ngoài chính trong văn bản, "" = chỉ Việt / Anh / Pháp.

    doc_lang: ngôn ngữ chính đã đoán (langdetect.detect_doc) nếu có sẵn, None -> tự đoán."""
    note = foreign_script(text)
    if note is None or note == _LATIN:
        lang = doc_lang if doc_lang is not None else detect_doc(text[:DOC_SAMPLE_CHARS])
        if lang == "de" and sum(c in _DE_LETTERS for c in text[:SCAN_CHARS]) >= MIN_DE_LETTERS:
            return GERMAN
    return note or ""

def _backfill(conn: sqlite3.Connection) -> None:
    known = sorted(labels() | {GERMAN})
    marks = ",".join("?" for _ in known)
    rows = conn.execute(
        f"SELECT id FROM sources WHERE status = 'ready' AND (lang_note IS NULL"
        f" OR (lang_note <> '' AND lang_note NOT IN ({marks})))", known).fetchall()
    for (sid,) in rows:
        row = conn.execute("SELECT substr(text, 1, ?) FROM source_contents WHERE source_id = ?",
                           (SCAN_CHARS, sid)).fetchone()
        note = lang_note(row[0] or "") if row else ""
        with conn:
            conn.execute("UPDATE sources SET lang_note = ? WHERE id = ?", (note, sid))

def foreign_sources(conn: sqlite3.Connection, notebook_id: str | None = None) -> list[dict]:
    """[{source_id, source_title, lang, notebook_id, notebook_title}] - các nguồn có chữ nước ngoài."""
    _backfill(conn)
    sql = ("SELECT s.id, s.title, s.lang_note, n.id, n.title FROM sources s JOIN notebooks n ON n.id = s.notebook_id"
           " WHERE s.status = 'ready' AND COALESCE(s.lang_note, '') <> ''")
    params: list = []
    if notebook_id:
        sql += " AND s.notebook_id = ?"
        params.append(notebook_id)
    return [{"source_id": r[0], "source_title": r[1], "lang": r[2], "notebook_id": r[3], "notebook_title": r[4]}
            for r in conn.execute(sql + " ORDER BY n.updated_at DESC", params)]

__all__ = ["GERMAN", "foreign_sources", "lang_note"]
