"""API sao lưu toàn bộ, xuất / nhập một notebook."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from starlette.datastructures import UploadFile

from ..db import get_db
from ..i18n import tr
from ..services import backup
from ..studio.export import ascii_filename, safe_filename

router = APIRouter(tags=["backup"])

MAX_IMPORT_UPLOAD = 1024 * 1024 * 1024  # 1 GB


@router.get("/backups")
def list_backups():
    return {"folder": str(backup.backups_dir()), "backups": backup.list_backups()}


@router.post("/backups", status_code=status.HTTP_201_CREATED)
async def create_backup():
    try:
        path = await asyncio.to_thread(backup.create_full_backup)
    except backup.BackupError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, exc.message) from exc
    return {"name": path.name, "size_bytes": path.stat().st_size, "folder": str(path.parent)}


@router.get("/backups/{name}")
def download_backup(name: str):
    path = backup.backup_path(name)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy bản sao lưu"))
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.delete("/backups/{name}")
def delete_backup(name: str):
    """Xoá một bản sao lưu (người dùng không cần nữa)."""
    path = backup.backup_path(name)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy bản sao lưu"))
    size = path.stat().st_size
    try:
        path.unlink()
    except OSError as exc:
        raise HTTPException(409, tr("Chưa xoá được (file đang được mở). Thử lại sau.")) from exc
    return {"freed_bytes": size, "backups": backup.list_backups()}

@router.delete("/backups")
def delete_all_backups():
    """Xoá mọi bản sao lưu (bấm tay và tự động)."""
    return {"freed_bytes": backup.delete_all_backups(), "backups": backup.list_backups()}

def _content_disposition(title: str) -> str:
    from urllib.parse import quote

    ext = ".researchbook.zip"
    return (f"attachment; filename=\"{ascii_filename(title, ext)}\"; "
            f"filename*=UTF-8''{quote(safe_filename(title, ext))}")


@router.get("/notebooks/{notebook_id}/export.zip")
async def export_notebook(notebook_id: str, background: BackgroundTasks, db: sqlite3.Connection = Depends(get_db)):
    nb = db.execute("SELECT title FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if nb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    fd, tmp = tempfile.mkstemp(suffix=".zip", dir=backup.backups_dir())
    os.close(fd)
    path = Path(tmp)
    try:
        await asyncio.to_thread(backup.export_notebook, db, notebook_id, path)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    background.add_task(path.unlink, missing_ok=True)
    return FileResponse(path, media_type="application/zip",
                        headers={"Content-Disposition": _content_disposition(nb["title"])})


@router.post("/notebooks/import", status_code=status.HTTP_201_CREATED)
async def import_notebook(request: Request):
    """Nhập notebook từ file .zip đã xuất (trường form "file"). Luôn tạo notebook MỚI."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_IMPORT_UPLOAD:
        raise HTTPException(413, tr("File quá lớn (tối đa 1 GB)."))
    form = await request.form(max_files=1, max_fields=5)
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(400, tr("Chưa chọn file (.zip) để nhập."))
        fd, tmp = tempfile.mkstemp(suffix=".zip", dir=backup.backups_dir())
        path = Path(tmp)
        try:
            size = 0
            with os.fdopen(fd, "wb") as out:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_IMPORT_UPLOAD:
                        raise HTTPException(413, tr("File quá lớn (tối đa 1 GB)."))
                    out.write(chunk)
            try:
                new_id = await asyncio.to_thread(backup.import_notebook, path)
            except backup.BackupError as exc:
                raise HTTPException(400, exc.message) from exc
        finally:
            path.unlink(missing_ok=True)
    finally:
        await form.close()
    return {"notebook_id": new_id}


__all__ = ["router"]
