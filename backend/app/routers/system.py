"""Phiên bản, kiểm tra cập nhật, tắt / cập nhật ResearchBook (nút trên thanh đầu trang)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..db import get_db
from ..i18n import tr

from ..schemas import SystemAction, SystemStatus
from ..services import report, system

router = APIRouter(tags=["system"])


@router.get("/system", response_model=SystemStatus)
def system_status(fresh: bool = False):
    """Phiên bản đang chạy và có bản cập nhật (mã nguồn mới hơn bản đang chạy) hay không."""
    return system.status(fresh=fresh)


@router.post("/system/shutdown", response_model=SystemAction, status_code=202)
def shutdown():
    """Tắt ResearchBook: dừng máy chủ và mọi tiến trình của start.bat (cửa sổ start.bat đóng lại)."""
    try:
        message = system.request("shutdown")
    except system.ControlError as exc:
        raise HTTPException(409, str(exc)) from exc
    return SystemAction(action="shutdown", message=message, instance=system.INSTANCE)


@router.post("/system/update", response_model=SystemAction, status_code=202)
def update():
    """Cập nhật: tắt bản đang chạy rồi để start.bat chạy lại (cài thư viện / build giao diện mới nếu cần)."""
    st = system.status(fresh=True)
    if not st["update_available"]:
        raise HTTPException(409, tr("Bạn đang dùng bản mới nhất, chưa có gì để cập nhật."))
    action = "update" if st["update_kind"] == "npm" else "restart"  # bản npm: tải bản mới rồi chạy lại
    try:
        message = system.request(action)
    except system.ControlError as exc:
        raise HTTPException(409, str(exc)) from exc
    return SystemAction(action=action, message=message, instance=system.INSTANCE)

@router.get("/system/report")
def bug_report(conn: sqlite3.Connection = Depends(get_db)):
    """Tệp báo lỗi (.txt): phiên bản, cấu hình, tình trạng, nhật ký gần đây - đã xoá key / mật khẩu (services/report.py)."""
    return Response(report.build(conn), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{report.filename()}"',
                             "Cache-Control": "no-store"})
