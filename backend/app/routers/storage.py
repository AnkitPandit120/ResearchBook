"""Cài đặt → Lưu trữ: toàn cảnh dung lượng, giữ / bỏ file gốc, dọn dẹp."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from ..db import get_db
from ..i18n import tr
from ..schemas import (
    StorageCleanupRequest,
    StorageCleanupResult,
    StorageFreeRequest,
    StorageFreeResult,
    StorageInfo,
    StorageSettingsUpdate,
)
from ..services import storage

router = APIRouter(prefix="/storage", tags=["storage"])


@router.get("", response_model=StorageInfo)
async def get_storage(db: sqlite3.Connection = Depends(get_db)):
    # Đo thư mục / thư viện mất vài trăm ms: chạy ngoài vòng lặp sự kiện.
    return await run_in_threadpool(storage.overview, db)


@router.put("/settings", response_model=StorageInfo)
def update_storage_settings(body: StorageSettingsUpdate, db: sqlite3.Connection = Depends(get_db)):
    if body.keep_originals is not None:
        storage.set_keep_originals(db, body.keep_originals)
    if body.compact_vectors is not None and body.compact_vectors != storage.compact_vectors(db):
        try:
            storage.set_compact_vectors(db, body.compact_vectors)
        except storage.CleanupBusy as exc:
            raise HTTPException(409, str(exc)) from exc
    return storage.overview(db)


@router.post("/free", response_model=StorageFreeResult)
def free_originals(body: StorageFreeRequest, db: sqlite3.Connection = Depends(get_db)):
    if body.notebook_id is not None and db.execute(
        "SELECT 1 FROM notebooks WHERE id = ?", (body.notebook_id,)
    ).fetchone() is None:
        raise HTTPException(404, tr("Không tìm thấy notebook"))
    return storage.free_originals(db, body.notebook_id)


@router.post("/cleanup", response_model=StorageCleanupResult)
def run_cleanup(body: StorageCleanupRequest, db: sqlite3.Connection = Depends(get_db)):
    unknown = set(body.keys) - set(storage.CLEANUP_ORDER)
    if unknown:
        raise HTTPException(422, tr("Mục dọn dẹp không hợp lệ: {keys}", keys=", ".join(sorted(unknown))))
    return storage.cleanup(db, body.keys)
