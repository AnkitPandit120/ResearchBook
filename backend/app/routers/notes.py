"""Ghi chú: tạo / sửa / xoá, và "Lưu vào ghi chú" từ một câu trả lời chat."""

from __future__ import annotations

import json
import re
import sqlite3

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..chat.citation_check import refresh_citations
from ..db import get_db, new_id, now_iso
from ..schemas import Note, NoteCreate, NoteUpdate
from ..studio.export import ascii_filename, note_to_markdown, safe_filename

router = APIRouter(tags=["notes"])

_COLS = "id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at"
_CITE = re.compile(r"\[\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\]")
_MD = re.compile(r"[#*_`>|~]+")


def _note(row: sqlite3.Row, db: sqlite3.Connection) -> Note:
    data = dict(row)
    try:
        data["citations"] = json.loads(data["citations"]) if data["citations"] else None
    except ValueError:
        data["citations"] = None
    data["citations"] = refresh_citations(db, data["citations"])
    try:
        data["meta"] = json.loads(data["meta"]) if data.get("meta") else None
    except ValueError:
        data["meta"] = None
    return Note(**data)


def _get(db: sqlite3.Connection, note_id: str) -> Note:
    row = db.execute(f"SELECT {_COLS} FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy ghi chú")
    return _note(row, db)


def _ensure_notebook(db: sqlite3.Connection, notebook_id: str) -> None:
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy notebook")


def title_from_text(text: str, fallback: str = "Ghi chú mới", limit: int = 80) -> str:
    """Tiêu đề tự động: dòng có chữ đầu tiên, bỏ markdown và trích dẫn."""
    for line in text.splitlines():
        t = " ".join(_MD.sub(" ", _CITE.sub("", line)).split()).strip(" -:.")
        if len(t) >= 3:
            if len(t) > limit:
                t = t[:limit].rsplit(" ", 1)[0] + "…"
            return t
    return fallback


def _insert(db, notebook_id, *, kind, title, content, citations=None, message_id=None) -> str:
    nid, ts = new_id(), now_iso()
    with db:
        db.execute(
            "INSERT INTO notes (id, notebook_id, kind, title, content, citations, message_id,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nid, notebook_id, kind, title, content,
             json.dumps(citations, ensure_ascii=False) if citations else None, message_id, ts, ts),
        )
        db.execute("UPDATE notebooks SET updated_at = ? WHERE id = ?", (ts, notebook_id))
    return nid


@router.get("/notebooks/{notebook_id}/notes", response_model=list[Note])
def list_notes(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    rows = db.execute(
        f"SELECT {_COLS} FROM notes WHERE notebook_id = ? ORDER BY updated_at DESC, rowid DESC",
        (notebook_id,),
    ).fetchall()
    return [_note(r, db) for r in rows]


@router.post("/notebooks/{notebook_id}/notes", response_model=Note, status_code=201)
def create_note(notebook_id: str, body: NoteCreate, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    title = " ".join((body.title or "").split()) or title_from_text(body.content)
    nid = _insert(db, notebook_id, kind=body.kind, title=title, content=body.content)
    return _get(db, nid)


@router.post("/messages/{message_id}/save-as-note", response_model=Note, status_code=201)
def save_message_as_note(message_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Lưu câu trả lời (kèm trích dẫn) thành ghi chú. Bấm lại lần nữa trả về ghi chú đã có."""
    msg = db.execute(
        "SELECT id, notebook_id, role, content, citations, status, reply_to FROM messages WHERE id = ?",
        (message_id,),
    ).fetchone()
    if msg is None:
        raise HTTPException(404, "Không tìm thấy tin nhắn")
    if msg["role"] != "assistant" or not msg["content"].strip():
        raise HTTPException(422, "Chỉ lưu được câu trả lời đã có nội dung")
    existing = db.execute(f"SELECT {_COLS} FROM notes WHERE message_id = ?", (message_id,)).fetchone()
    if existing is not None:
        return _note(existing, db)
    question = None
    if msg["reply_to"]:
        q = db.execute("SELECT content FROM messages WHERE id = ?", (msg["reply_to"],)).fetchone()
        question = q["content"] if q else None
    title = title_from_text(question or msg["content"], fallback="Câu trả lời đã lưu")
    try:
        citations = json.loads(msg["citations"]) if msg["citations"] else None
    except ValueError:
        citations = None
    nid = _insert(db, msg["notebook_id"], kind="chat", title=title, content=msg["content"],
                  citations=citations, message_id=message_id)
    return _get(db, nid)


@router.get("/notes/{note_id}", response_model=Note)
def get_note(note_id: str, db: sqlite3.Connection = Depends(get_db)):
    return _get(db, note_id)


@router.patch("/notes/{note_id}", response_model=Note)
def update_note(note_id: str, body: NoteUpdate, db: sqlite3.Connection = Depends(get_db)):
    note = _get(db, note_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is None:
        raise HTTPException(422, "Tiêu đề không được để trống")
    if "content" in changes and changes["content"] is None:
        changes.pop("content")
    if changes:
        ts = now_iso()
        cols = ", ".join(f"{k} = ?" for k in changes)  # chỉ title/content
        with db:
            db.execute(f"UPDATE notes SET {cols}, updated_at = ? WHERE id = ?", (*changes.values(), ts, note_id))
            db.execute("UPDATE notebooks SET updated_at = ? WHERE id = ?", (ts, note.notebook_id))
    return _get(db, note_id)


@router.get("/notes/{note_id}/export.md", response_class=Response,
            responses={200: {"content": {"text/markdown": {}}}})
def export_note_markdown(note_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Tải ghi chú về dạng Markdown, kèm danh sách nguồn trích dẫn (tên nguồn, trang, đoạn trích)."""
    note = _get(db, note_id)
    nb = db.execute("SELECT title FROM notebooks WHERE id = ?", (note.notebook_id,)).fetchone()
    text = note_to_markdown(note.model_dump(), nb["title"] if nb else None)
    disposition = (
        f'attachment; filename="{ascii_filename(note.title)}"; '
        f"filename*=UTF-8''{quote(safe_filename(note.title))}"
    )
    return Response(
        content=text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": disposition},
    )


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: str, db: sqlite3.Connection = Depends(get_db)):
    _get(db, note_id)
    with db:
        db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
