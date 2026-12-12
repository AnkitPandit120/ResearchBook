"""API thử truy xuất: xem chat sẽ gửi những đoạn nào cho AI (hữu ích để gỡ lỗi)."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..retrieval import retrieve
from ..schemas import IndexStatus, RetrieveRequest, RetrieveResponse

router = APIRouter(tags=["retrieval"])


@router.post("/notebooks/{notebook_id}/retrieve", response_model=RetrieveResponse)
def retrieve_endpoint(
    notebook_id: str, body: RetrieveRequest, db: sqlite3.Connection = Depends(get_db)
):
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(404, "Không tìm thấy notebook")
    result = retrieve(
        db,
        notebook_id,
        body.query,
        mode=body.mode,  # type: ignore[arg-type]
        top_k=body.top_k,
        context_window=body.context_window,
        source_ids=body.source_ids,
    )
    return RetrieveResponse(**asdict(result))


@router.get("/notebooks/{notebook_id}/index-status", response_model=IndexStatus)
def index_status_endpoint(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Tiến độ "mã hoá" (chỉ mục tìm theo ý nghĩa) của notebook. Còn đoạn chưa nhúng mà không có lượt
    nào đang chạy thì khởi động một lượt (tự phục hồi sau khi tải model / khởi động lại)."""
    from ..retrieval.embedding import embed_in_background, index_status

    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(404, "Không tìm thấy notebook")
    st = index_status(db, notebook_id)
    if st["enabled"] and st["phase"] in ("indexing", "downloading"):
        embed_in_background(notebook_id)
    return IndexStatus(**st)
