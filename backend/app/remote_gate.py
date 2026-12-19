"""Cổng bảo vệ cho truy cập từ điện thoại (chỉ gắn vào máy chủ HTTPS mở thêm cho điện thoại - xem services/remote.py).

Thứ tự kiểm tra mỗi request:
1. Chỉ HTTP (không websocket), máy gửi phải ở mạng nội bộ.
2. Host là IP nội bộ / tên máy này (chống DNS rebinding).
3. Không có tài liệu API (/docs, /openapi.json) từ xa.
4. Request ghi dữ liệu: Origin phải đúng https://<Host> và không phải cross-site (chống CSRF; cookie còn SameSite=Strict).
5. /api cần phiên đăng nhập (cookie rb_remote), trừ đăng nhập / trạng thái / health. Giao diện (tệp tĩnh) tải được để
   hiện màn hình đăng nhập - không chứa dữ liệu.
6. Việc chỉ làm trên máy tính (API key, sao lưu, cập nhật / tắt, Bộ cài, cài đặt điện thoại, báo lỗi): 403.
Qua hết thì đánh dấu scope["researchbook.remote"] để LocalOnlyMiddleware bỏ kiểm tra Host 127.0.0.1 (đã kiểm ở đây).
"""

from __future__ import annotations

import json
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .db import connect
from .i18n import N_, LangMiddleware, tr
from .services import remote

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PUBLIC_API = {"/api/remote/session", "/api/remote/login", "/api/remote/logout", "/api/health"}
NEVER_REMOTE = ("/docs", "/redoc", "/openapi.json")
# Từ điện thoại không làm được (mọi phương thức): tải toàn bộ dữ liệu, nhật ký, cài đặt điện thoại.
HOST_ONLY_ALL = ("/api/backups", "/api/system/report", "/api/remote/")
# Từ điện thoại chỉ xem, không sửa: API key / model / đọc hiểu, ngân sách, cập nhật / tắt, Bộ cài, hướng dẫn lần đầu,
# giữ / giải phóng file gốc hàng loạt.
HOST_ONLY_WRITE = ("/api/settings/", "/api/system/", "/api/addons", "/api/budget", "/api/onboarding/", "/api/storage")
HOST_ONLY_MESSAGE = N_("Việc này chỉ làm được trên máy tính đang chạy ResearchBook.")


def host_only(path: str, method: str) -> bool:
    if path in PUBLIC_API:
        return False
    if path.startswith(HOST_ONLY_ALL) or path == "/api/remote":
        return True
    return method not in SAFE_METHODS and path.startswith(HOST_ONLY_WRITE)


def read_cookie(header: str, name: str) -> str | None:
    """Đọc một cookie theo kiểu dễ dãi như trình duyệt (cookie lạ / sai chuẩn của web khác chạy cùng máy - mọi cổng
    cùng IP dùng chung cookie - không làm mất cookie của ResearchBook như http.cookies.SimpleCookie)."""
    for part in header.split(";"):
        key, sep, value = part.strip().partition("=")
        if sep and key.strip() == name:
            value = value.strip()
            return value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value
    return None


def _split_host(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value[1:].split("]")[0]
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


class RemoteGate:
    def __init__(self, app: ASGIApp):
        self.app = app
        # Cổng đứng trước app (và LangMiddleware của app): tự đặt ngôn ngữ (X-RB-Lang) cho thông báo chặn.
        self._with_lang = LangMiddleware(self._gate)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._with_lang(scope, receive, send)

    async def _gate(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        client = scope.get("client") or ("", 0)
        if not remote.is_private(client[0]):
            await _reject(send, 403, tr("Chỉ mở được từ máy trong cùng mạng nội bộ."))
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host_header = headers.get("host", "")
        if not host_header or not remote.host_allowed(_split_host(host_header)):
            await _reject(send, 421, tr("Địa chỉ không hợp lệ. Hãy mở đúng địa chỉ hiện trong Cài đặt → Điện thoại."))
            return
        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET")
        if path.startswith(NEVER_REMOTE):
            await _reject(send, 404, tr("Không có trang này."))
            return
        if method not in SAFE_METHODS:
            origin = headers.get("origin")
            expected = f"https://{host_header.strip().lower()}"
            if headers.get("sec-fetch-site") == "cross-site" or not origin or origin.lower() != expected:
                await _reject(send, 403, tr("Yêu cầu từ trang web khác bị chặn."))
                return
        session_id = None
        token = read_cookie(headers.get("cookie", ""), remote.COOKIE)
        if token:
            conn = connect()
            try:
                session_id = remote.session_for(conn, token)
            finally:
                conn.close()
        if path.startswith("/api/") and path not in PUBLIC_API and session_id is None:
            await _reject(send, 401, tr("Cần đăng nhập."), code="remote_login")
            return
        if host_only(path, method):
            await _reject(send, 403, tr(HOST_ONLY_MESSAGE), code="host_only")
            return

        scope = {**scope, "researchbook.remote": True, "researchbook.session": session_id}
        is_api = path.startswith("/api/")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start" and is_api:
                message["headers"] = [*message.get("headers", []), (b"cache-control", b"no-store")]
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def _reject(send: Send, status: int, message: str, code: str | None = None) -> None:
    payload = {"detail": message, **({"code": code} if code else {})}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff")],
    })
    await send({"type": "http.response.body", "body": body})

