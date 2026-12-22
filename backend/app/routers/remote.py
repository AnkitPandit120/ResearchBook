"""Cài đặt → Điện thoại (chỉ trên máy tính) và đăng nhập từ điện thoại. Xem services/remote.py, app/remote_gate.py."""

from __future__ import annotations

import asyncio
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..db import get_db
from ..i18n import tr
from ..services import festive_logos, remote, remote_server

router = APIRouter(prefix="/remote", tags=["remote"])


class RemoteLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=remote.MAX_PASSWORD)


class RemoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    password: str | None = Field(default=None, max_length=remote.MAX_PASSWORD)


def _is_remote(request: Request) -> bool:
    return bool(request.scope.get("researchbook.remote"))


@router.get("/session")
def session(request: Request):
    """Giao diện hỏi trước khi vẽ: đang mở từ điện thoại không, đã đăng nhập chưa (trên máy tính: luôn đã "đăng nhập"),
    đã cài bộ logo theo dịp lễ chưa (màn hình đăng nhập cũng có logo)."""
    remote_view = _is_remote(request)
    return {"remote": remote_view,
            "authenticated": (not remote_view) or bool(request.scope.get("researchbook.session")),
            "festive_logos": festive_logos.ready()}


@router.post("/login")
def login(body: RemoteLogin, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    if not _is_remote(request):
        raise HTTPException(400, tr("Trên máy tính không cần đăng nhập."))
    ip = request.client.host if request.client else "?"
    wait = remote.limiter.wait(ip)
    if wait:
        raise HTTPException(429, tr("Sai mật khẩu nhiều lần. Thử lại sau {n} giây.", n=wait),
                            headers={"Retry-After": str(wait)})
    if not remote.verify_password(conn, body.password):
        remote.limiter.failed(ip)
        raise HTTPException(401, tr("Sai mật khẩu."))
    remote.limiter.succeeded(ip)
    token = remote.create_session(conn, request.headers.get("user-agent"), ip)
    response.set_cookie(remote.COOKIE, token, max_age=remote.SESSION_DAYS * 86400, path="/", secure=True,
                        httponly=True, samesite="strict")
    return {"remote": True, "authenticated": True}


@router.post("/logout")
def logout(request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    # Xoá theo cả vé trong cookie lẫn phiên RemoteGate đã nhận ra (chắc chắn hết phiên dù cookie đọc lệch).
    remote.end_session(conn, request.cookies.get(remote.COOKIE))
    session_id = request.scope.get("researchbook.session")
    if session_id:
        remote.revoke(conn, session_id)
    response.delete_cookie(remote.COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return {"remote": _is_remote(request), "authenticated": False}


# ------------------------------------------------------------------ chỉ trên máy tính (RemoteGate chặn từ điện thoại)


def _host_only(request: Request) -> None:
    if _is_remote(request):  # RemoteGate đã chặn; chốt thêm một lớp
        raise HTTPException(403, tr("Việc này chỉ làm được trên máy tính đang chạy ResearchBook."))


@router.get("")
def status(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    _host_only(request)
    return remote.status(conn)


@router.put("")
async def update(body: RemoteUpdate, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    """Đặt / đổi mật khẩu và bật / tắt. Có hiệu lực ngay (mở / đóng cổng cho điện thoại, không cần khởi động lại)."""
    _host_only(request)
    try:
        if body.password is not None:   # scrypt ~0,1 giây: không chặn vòng sự kiện
            await asyncio.to_thread(remote.set_password, conn, body.password)
        if body.enabled is not None:
            remote.set_enabled(conn, body.enabled)
    except remote.RemoteError as exc:
        raise HTTPException(400, str(exc)) from exc
    await remote_server.restart(request.app)
    return remote.status(conn)


@router.delete("/sessions")
def logout_all(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    _host_only(request)
    remote.revoke_all(conn)
    return remote.status(conn)


@router.delete("/sessions/{session_id}")
def logout_one(session_id: str, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    _host_only(request)
    remote.revoke(conn, session_id)
    return remote.status(conn)
