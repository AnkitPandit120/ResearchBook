"""CRUD notebook + mật khẩu bảo vệ notebook (services/notebook_lock.py)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from ..db import get_db, new_id, now_iso
from ..i18n import tr
from ..schemas import (
    Notebook,
    NotebookCreate,
    NotebookCreated,
    NotebookPasswordResult,
    NotebookPasswordUpdate,
    NotebookAnswerLang,
    NotebookPin,
    NotebookUnlock,
    NotebookUnlockResult,
    NotebookUpdate,
)
from ..services import notebook_lock as lock
from ..services.autotitle import UNTITLED_NOTEBOOK
from .sources import remove_notebook_files

router = APIRouter(prefix="/notebooks", tags=["notebooks"])

_SELECT = """
SELECT n.id, n.title, n.emoji, n.description, n.password_hash IS NOT NULL AS has_password,
       n.pinned_at IS NOT NULL AS pinned, n.answer_lang, n.created_at, n.updated_at,
       (SELECT COUNT(*) FROM sources s WHERE s.notebook_id = n.id) AS source_count
FROM notebooks n
"""

def _tokens(request: Request) -> str | None:
    return request.headers.get(lock.HEADER)

def _out(row: sqlite3.Row, tokens: str | None) -> Notebook:
    data = dict(row)
    data["has_password"] = bool(data["has_password"])
    data["pinned"] = bool(data["pinned"])
    data["locked"] = data["has_password"] and not lock.check(data["id"], tokens)
    if data["locked"]:
        # Đang khoá: chỉ lộ tên + biểu tượng (để nhận ra notebook), giấu mô tả và số nguồn.
        data["description"] = None
        data["source_count"] = 0
    return Notebook(**data)

def _row_or_404(db: sqlite3.Connection, notebook_id: str) -> sqlite3.Row:
    row = db.execute(_SELECT + " WHERE n.id = ?", (notebook_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    return row

def _get_or_404(db: sqlite3.Connection, notebook_id: str, tokens: str | None = None) -> Notebook:
    return _out(_row_or_404(db, notebook_id), tokens)

@router.get("", response_model=list[Notebook])
def list_notebooks(request: Request, db: sqlite3.Connection = Depends(get_db)):
    # Notebook đã ghim đứng đầu (mới dùng trước), rồi tới các notebook khác.
    rows = db.execute(_SELECT + " ORDER BY n.pinned_at IS NULL, n.updated_at DESC").fetchall()
    tokens = _tokens(request)
    return [_out(r, tokens) for r in rows]

@router.post("", response_model=NotebookCreated, status_code=status.HTTP_201_CREATED)
def create_notebook(body: NotebookCreate, db: sqlite3.Connection = Depends(get_db)):
    nid, ts = new_id(), now_iso()
    locked = 0 if body.title == UNTITLED_NOTEBOOK else 1
    pw_hash = lock.hash_password(body.password) if body.password else None
    # Bộ đọc hiểu chọn sẵn cho sổ tay mới (Cài đặt → Đọc hiểu nguồn); không có thì dùng bộ mặc định.
    from ..services.ai_config import load_new_notebook_embedding

    embedding = load_new_notebook_embedding()
    with db:
        db.execute(
            "INSERT INTO notebooks (id, title, emoji, description, password_hash, title_locked, created_at, updated_at,"
            " embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nid, body.title, body.emoji, body.description, pw_hash, locked, ts, ts, embedding),
        )
    token = None
    if pw_hash:
        lock.invalidate()
        token = lock.issue(nid)  # người vừa tạo vào thẳng notebook, không phải nhập lại mật khẩu
    nb = _get_or_404(db, nid, token)
    return NotebookCreated(**nb.model_dump(), unlock_token=token)

@router.get("/{notebook_id}", response_model=Notebook)
def get_notebook(notebook_id: str, request: Request, db: sqlite3.Connection = Depends(get_db)):
    return _get_or_404(db, notebook_id, _tokens(request))

@router.patch("/{notebook_id}", response_model=Notebook)
def update_notebook(
    notebook_id: str, body: NotebookUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)
):
    _row_or_404(db, notebook_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is None:
        raise HTTPException(422, tr("Tiêu đề không được để trống"))
    if changes:
        if "title" in changes:
            changes["title_locked"] = 1
        cols = ", ".join(f"{k} = ?" for k in changes)  # chỉ title / emoji / description (schema chặn trường lạ)
        with db:
            db.execute(
                f"UPDATE notebooks SET {cols}, updated_at = ? WHERE id = ?",
                (*changes.values(), now_iso(), notebook_id),
            )
    return _get_or_404(db, notebook_id, _tokens(request))

@router.put("/{notebook_id}/answer-lang", response_model=Notebook)
def set_answer_lang(notebook_id: str, body: NotebookAnswerLang, request: Request,
                    db: sqlite3.Connection = Depends(get_db)):
    """Ngôn ngữ trả lời (chat, gợi ý câu hỏi, Studio, cách tìm theo từ khoá). Là thiết lập, không phải nội dung:
    không đổi "cập nhật lúc" (notebook không nhảy lên đầu danh sách)."""
    _row_or_404(db, notebook_id)
    with db:
        db.execute("UPDATE notebooks SET answer_lang = ? WHERE id = ?", (body.answer_lang, notebook_id))
    return _get_or_404(db, notebook_id, _tokens(request))

@router.put("/{notebook_id}/pin", response_model=Notebook)
def pin_notebook(notebook_id: str, body: NotebookPin, request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Ghim / bỏ ghim (chỉ đổi thứ tự trong danh sách: không đổi "cập nhật lúc", làm được cả khi notebook đang khoá)."""
    _row_or_404(db, notebook_id)
    with db:
        db.execute("UPDATE notebooks SET pinned_at = ? WHERE id = ?", (now_iso() if body.pinned else None, notebook_id))
    return _get_or_404(db, notebook_id, _tokens(request))

@router.delete("/{notebook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notebook(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    _row_or_404(db, notebook_id)
    with db:
        # ON DELETE CASCADE xoá luôn sources, chunks (và chỉ mục FTS qua trigger),
        # messages, notes.
        db.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
    remove_notebook_files(notebook_id)
    lock.revoke_notebook(notebook_id)
    lock.invalidate()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# ------------------------------------------------------------------ mật khẩu

def _password_hash(db: sqlite3.Connection, notebook_id: str) -> str | None:
    row = db.execute("SELECT password_hash FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    return row["password_hash"]

def _verify_or_raise(notebook_id: str, password: str | None, stored: str) -> None:
    """Kiểm tra mật khẩu, có giới hạn số lần sai (5 lần -> chờ 30 giây)."""
    wait = lock.retry_after(notebook_id)
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            tr("Nhập sai quá nhiều lần. Hãy thử lại sau {n} giây.", n=wait))
    if not password or not lock.verify_password(password, stored):
        lock.record_failure(notebook_id)
        raise HTTPException(status.HTTP_403_FORBIDDEN, tr("Mật khẩu không đúng."))
    lock.record_success(notebook_id)

@router.post("/{notebook_id}/unlock", response_model=NotebookUnlockResult)
def unlock_notebook(notebook_id: str, body: NotebookUnlock, db: sqlite3.Connection = Depends(get_db)):
    """Nhập đúng mật khẩu -> vé mở khoá (giao diện gửi lại trong header X-Notebook-Key)."""
    stored = _password_hash(db, notebook_id)
    if not stored:
        raise HTTPException(status.HTTP_409_CONFLICT, tr("Notebook này không đặt mật khẩu."))
    _verify_or_raise(notebook_id, body.password, stored)
    return NotebookUnlockResult(token=lock.issue(notebook_id))

@router.post("/{notebook_id}/lock", status_code=status.HTTP_204_NO_CONTENT)
def lock_notebook(notebook_id: str, request: Request):
    """Khoá lại (rời notebook / bấm "Khoá ngay"): huỷ vé mở khoá đang gửi kèm."""
    lock.revoke(notebook_id, _tokens(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.put("/{notebook_id}/password", response_model=NotebookPasswordResult)
def set_password(notebook_id: str, body: NotebookPasswordUpdate, db: sqlite3.Connection = Depends(get_db)):
    """Đặt / đổi / gỡ mật khẩu. Đã có mật khẩu thì phải nhập đúng mật khẩu hiện tại."""
    stored = _password_hash(db, notebook_id)
    if stored:
        _verify_or_raise(notebook_id, body.current_password, stored)
    elif not body.new_password:
        raise HTTPException(422, tr("Hãy nhập mật khẩu mới."))
    new_hash = lock.hash_password(body.new_password) if body.new_password else None
    with db:
        db.execute("UPDATE notebooks SET password_hash = ?, updated_at = ? WHERE id = ?",
                   (new_hash, now_iso(), notebook_id))
    # Vé cũ hết hiệu lực; người vừa đổi mật khẩu vẫn ở trong notebook (cấp vé mới).
    lock.revoke_notebook(notebook_id)
    lock.invalidate()
    token = lock.issue(notebook_id) if new_hash else None
    return NotebookPasswordResult(has_password=bool(new_hash), unlock_token=token)
