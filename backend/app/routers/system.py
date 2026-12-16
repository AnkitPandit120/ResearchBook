"""Phiên bản, kiểm tra cập nhật, tắt / cập nhật ResearchBook (nút trên thanh đầu trang)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import SystemAction, SystemStatus
from ..services import system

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
        raise HTTPException(409, "Bạn đang dùng bản mới nhất, chưa có gì để cập nhật.")
    action = "update" if st["update_kind"] == "npm" else "restart"  # bản npm: tải bản mới rồi chạy lại
    try:
        message = system.request(action)
    except system.ControlError as exc:
        raise HTTPException(409, str(exc)) from exc
    return SystemAction(action=action, message=message, instance=system.INSTANCE)
