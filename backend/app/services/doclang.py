"""Nguồn nào có chữ nước ngoài (tiếng Nhật, Trung, Hàn, Nga...)? - để gợi ý bộ đọc hiểu đa ngôn ngữ đúng lúc.

Tính khi nguồn xử lý xong (ingestion: sources.lang_note); nguồn có từ trước bản 1.8.5 thì tính bù ở đây, lần đầu cần.
Nhãn đã lưu không còn trong retrieval/vien.py (đổi tên / đổi cách tính, vd. từ khi bộ Việt–Anh đọc được cả tiếng Pháp:
nhãn cũ "chữ Latin có dấu khác tiếng Việt (Đức, Pháp...)") thì cũng tính lại.
"""

from __future__ import annotations

import sqlite3

from ..retrieval.vien import SCAN_CHARS, foreign_script, labels


def _backfill(conn: sqlite3.Connection) -> None:
    known = sorted(labels())
    marks = ",".join("?" for _ in known)
    rows = conn.execute(
        f"SELECT id FROM sources WHERE status = 'ready' AND (lang_note IS NULL"
        f" OR (lang_note <> '' AND lang_note NOT IN ({marks})))", known).fetchall()
    for (sid,) in rows:
        row = conn.execute("SELECT substr(text, 1, ?) FROM source_contents WHERE source_id = ?",
                           (SCAN_CHARS, sid)).fetchone()
        note = foreign_script(row[0] or "") if row else None
        with conn:
            conn.execute("UPDATE sources SET lang_note = ? WHERE id = ?", (note or "", sid))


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


__all__ = ["foreign_sources"]
