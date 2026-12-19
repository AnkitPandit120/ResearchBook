"""Thư mục nguồn trong notebook (cột Nguồn → Xem theo thư mục). Một nguồn có thể nằm trong nhiều thư mục (như nhãn);
xoá thư mục không xoá nguồn. Đường dẫn nằm dưới /notebooks/{id}/ nên notebook có mật khẩu được bảo vệ như mọi phần khác.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..db import get_db, new_id, now_iso
from ..i18n import tr
from ..schemas import FolderCreate, FolderUpdate, SourceFolder, SourceFoldersUpdate

router = APIRouter(prefix="/notebooks", tags=["folders"])

MAX_FOLDERS = 200


def _clean(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(422, tr("Tên thư mục không được để trống."))
    return name


def _ensure_notebook(db: sqlite3.Connection, notebook_id: str) -> None:
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))


def _folder(db: sqlite3.Connection, notebook_id: str, folder_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM source_folders WHERE id = ? AND notebook_id = ?", (folder_id, notebook_id)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy thư mục"))
    return row


def _name_taken(db: sqlite3.Connection, notebook_id: str, name: str, except_id: str | None = None) -> bool:
    for (other_id, other) in db.execute("SELECT id, name FROM source_folders WHERE notebook_id = ?", (notebook_id,)):
        if other_id != except_id and other.casefold() == name.casefold():
            return True
    return False


def list_folders(db: sqlite3.Connection, notebook_id: str) -> list[SourceFolder]:
    members: dict[str, list[str]] = {}
    for fid, sid in db.execute(
            "SELECT i.folder_id, i.source_id FROM source_folder_items i JOIN sources s ON s.id = i.source_id"
            " JOIN source_folders f ON f.id = i.folder_id WHERE f.notebook_id = ? ORDER BY s.created_at, s.rowid",
            (notebook_id,)):
        members.setdefault(fid, []).append(sid)
    rows = db.execute("SELECT id, name, position FROM source_folders WHERE notebook_id = ?"
                      " ORDER BY position, created_at", (notebook_id,)).fetchall()
    return [SourceFolder(id=r["id"], name=r["name"], position=r["position"], source_ids=members.get(r["id"], []))
            for r in rows]


@router.get("/{notebook_id}/folders", response_model=list[SourceFolder])
def get_folders(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    return list_folders(db, notebook_id)


@router.post("/{notebook_id}/folders", response_model=SourceFolder, status_code=status.HTTP_201_CREATED)
def create_folder(notebook_id: str, body: FolderCreate, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    name = _clean(body.name)
    count, last = db.execute("SELECT COUNT(*), COALESCE(MAX(position), -1) FROM source_folders WHERE notebook_id = ?",
                             (notebook_id,)).fetchone()
    if count >= MAX_FOLDERS:
        raise HTTPException(409, tr("Mỗi notebook có tối đa {n} thư mục.", n=MAX_FOLDERS))
    if _name_taken(db, notebook_id, name):
        raise HTTPException(409, tr("Đã có thư mục “{name}”.", name=name))
    fid = new_id()
    with db:
        db.execute("INSERT INTO source_folders (id, notebook_id, name, position, created_at) VALUES (?, ?, ?, ?, ?)",
                   (fid, notebook_id, name, last + 1, now_iso()))
    return SourceFolder(id=fid, name=name, position=last + 1, source_ids=[])


@router.patch("/{notebook_id}/folders/{folder_id}", response_model=list[SourceFolder])
def update_folder(notebook_id: str, folder_id: str, body: FolderUpdate, db: sqlite3.Connection = Depends(get_db)):
    """Đổi tên và / hoặc chuyển thư mục tới vị trí `position` (các thư mục khác dồn lại). Trả về danh sách mới."""
    _folder(db, notebook_id, folder_id)
    with db:
        if body.name is not None:
            name = _clean(body.name)
            if _name_taken(db, notebook_id, name, except_id=folder_id):
                raise HTTPException(409, tr("Đã có thư mục “{name}”.", name=name))
            db.execute("UPDATE source_folders SET name = ? WHERE id = ?", (name, folder_id))
        if body.position is not None:
            ids = [r[0] for r in db.execute("SELECT id FROM source_folders WHERE notebook_id = ?"
                                            " ORDER BY position, created_at", (notebook_id,))]
            ids.remove(folder_id)
            ids.insert(min(body.position, len(ids)), folder_id)
            db.executemany("UPDATE source_folders SET position = ? WHERE id = ?", [(i, fid) for i, fid in enumerate(ids)])
    return list_folders(db, notebook_id)


@router.delete("/{notebook_id}/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(notebook_id: str, folder_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Xoá thư mục; các nguồn trong đó vẫn còn (chỉ bỏ khỏi thư mục)."""
    _folder(db, notebook_id, folder_id)
    with db:
        db.execute("DELETE FROM source_folders WHERE id = ?", (folder_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{notebook_id}/sources/{source_id}/folders", response_model=list[SourceFolder])
def set_source_folders(notebook_id: str, source_id: str, body: SourceFoldersUpdate,
                       db: sqlite3.Connection = Depends(get_db)):
    """Đặt các thư mục chứa một nguồn (rỗng = không thuộc thư mục nào). Trả về danh sách thư mục mới."""
    if db.execute("SELECT 1 FROM sources WHERE id = ? AND notebook_id = ?", (source_id, notebook_id)).fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy nguồn"))
    wanted = list(dict.fromkeys(body.folder_ids))
    if wanted:
        marks = ",".join("?" for _ in wanted)
        found = {r[0] for r in db.execute(f"SELECT id FROM source_folders WHERE notebook_id = ? AND id IN ({marks})",
                                          (notebook_id, *wanted))}
        if found != set(wanted):
            raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy thư mục"))
    with db:
        db.execute("DELETE FROM source_folder_items WHERE source_id = ?", (source_id,))
        db.executemany("INSERT INTO source_folder_items (folder_id, source_id) VALUES (?, ?)",
                       [(fid, source_id) for fid in wanted])
    return list_folders(db, notebook_id)
