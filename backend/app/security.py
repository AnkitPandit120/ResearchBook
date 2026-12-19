"""Bảo vệ máy chủ cục bộ khỏi trang web lạ chạy trong trình duyệt của người dùng.

ResearchBook nghe ở 127.0.0.1 nên máy khác không truy cập được, nhưng MỘT TRANG WEB LẠ đang
mở trong trình duyệt của bạn vẫn có thể gửi request tới http://127.0.0.1:8000. Middleware này:

1. Chặn DNS rebinding: chỉ nhận Host là localhost / 127.0.0.1 / [::1] / tên trong
   ALLOWED_HOSTS. (Trang lạ trỏ tên miền của nó về 127.0.0.1 sẽ gửi Host = tên miền đó.)
2. Chặn CSRF: request thay đổi dữ liệu (POST/PATCH/PUT/DELETE) tới /api phải đến từ chính
   ResearchBook - kiểm tra header Origin (và Sec-Fetch-Site nếu có). Công cụ dòng lệnh
   (curl, PowerShell, script) không gửi Origin nên vẫn dùng được.
3. Giới hạn kích thước body JSON (upload file có giới hạn riêng).
4. Thêm header bảo mật: nosniff, chặn nhúng iframe, CSP cho giao diện.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .i18n import tr

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_JSON_BODY = 10 * 1024 * 1024  # 10 MB: dư cho "dán văn bản" (tối đa 2 triệu ký tự)

# Giao diện chỉ tải tài nguyên từ chính nó; style inline cần cho thư viện / thẻ trích dẫn.
DOCS_PATHS = {"/docs", "/redoc", "/docs/oauth2-redirect"}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; font-src 'self' data:; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)


def _host_only(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]")[0] + "]"
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, *, extra_hosts: set[str] | None = None):
        self.app = app
        env_hosts = {h.strip().lower() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()}
        self.allowed = LOCAL_HOSTS | env_hosts | (extra_hosts or set())
        self.csp = CSP

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host = _host_only(headers.get("host", ""))
        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET")

        # Request từ điện thoại đã qua RemoteGate (app/remote_gate.py: mạng nội bộ, Host, Origin, đăng nhập).
        via_remote = bool(scope.get("researchbook.remote"))

        if host and host not in self.allowed and not via_remote:
            await _reject(send, 421, tr("Tên máy chủ không hợp lệ. Hãy mở ResearchBook bằng http://127.0.0.1:8000"))
            return

        if path.startswith("/api/") and method in UNSAFE_METHODS:
            origin = headers.get("origin")
            site = headers.get("sec-fetch-site")
            if not via_remote and (site == "cross-site" or (origin and origin != "null"
                                                            and _host_only(urlsplit(origin).netloc) not in self.allowed)):
                await _reject(send, 403, tr("Yêu cầu từ trang web khác bị chặn."))
                return
            if origin == "null":
                await _reject(send, 403, tr("Yêu cầu từ trang web khác bị chặn."))
                return
            ctype = headers.get("content-type", "")
            if not ctype.startswith("multipart/form-data"):
                length = headers.get("content-length", "")
                if length.isdigit() and int(length) > MAX_JSON_BODY:
                    await _reject(send, 413, tr("Dữ liệu gửi lên quá lớn."))
                    return
                # Đọc trước body (kể cả gửi dạng chunked, không có Content-Length) và dừng ngay
                # khi vượt giới hạn; sau đó trả lại nguyên body cho ứng dụng.
                body = await _read_limited(receive, MAX_JSON_BODY)
                if body is None:
                    await _reject(send, 413, tr("Dữ liệu gửi lên quá lớn."))
                    return
                receive = _replay(body, receive)

        # /docs, /redoc (Swagger/ReDoc của FastAPI) cần script inline + CDN nên không gắn CSP.
        is_api = path.startswith("/api/") or path in DOCS_PATHS

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                ]
                if not is_api:
                    extra.append((b"content-security-policy", self.csp.encode()))
                elif not any(k.lower() == b"cache-control" for k, _ in message.get("headers", [])):
                    extra.append((b"cache-control", b"no-store"))
                message["headers"] = list(message.get("headers", [])) + extra
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def _read_limited(receive: Receive, limit: int) -> bytes | None:
    """Đọc hết body; None nếu vượt `limit` byte (ngừng đọc ngay khi vượt)."""
    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            break
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            break
    return b"".join(chunks)


def _replay(body: bytes, receive: Receive) -> Receive:
    """Trả body đã đọc cho ứng dụng; các lần gọi sau chuyển tiếp tới receive gốc
    (để StreamingResponse vẫn nhận được http.disconnect khi client ngắt)."""
    sent = False

    async def wrapped() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return wrapped


async def _reject(send: Send, status: int, message: str) -> None:
    import json

    body = json.dumps({"detail": message}, ensure_ascii=False).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"x-content-type-options", b"nosniff")],
    })
    await send({"type": "http.response.body", "body": body})
