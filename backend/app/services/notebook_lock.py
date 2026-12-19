"""Mật khẩu bảo vệ notebook.

- Mật khẩu KHÔNG được lưu: chỉ lưu mã băm PBKDF2-SHA256 có muối ngẫu nhiên (600.000 vòng, ~0,5 giây
  mỗi lần kiểm tra trên máy yếu - đoán thử hàng loạt rất chậm).
- Nhập đúng mật khẩu -> máy chủ cấp một "vé mở khoá" ngẫu nhiên (chỉ nằm trong bộ nhớ máy chủ, hết hạn
  sau 12 giờ không dùng, mất khi tắt máy chủ). Giao diện gửi vé trong header X-Notebook-Key (tải file
  thì dùng ?unlock=...). Rời notebook / đổi mật khẩu -> vé bị huỷ.
- NotebookLockMiddleware chặn MỌI API đọc / sửa nội dung của notebook đang khoá (nguồn, đoạn trích,
  chat, ghi chú, Studio, xuất .zip...) khi thiếu vé hợp lệ: trả 423. Chặn ở một chỗ nên API mới thêm
  sau này dưới các đường dẫn đó cũng tự được bảo vệ.
- Sai mật khẩu 5 lần liên tiếp -> tạm khoá 30 giây.

Lưu ý: đây là khoá trên giao diện để người khác dùng chung máy không mở được notebook của bạn. Dữ
liệu trong thư mục data/ KHÔNG bị mã hoá: ai mở được file trên ổ đĩa vẫn đọc được.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import unicodedata
from urllib.parse import parse_qs

import anyio
from starlette.types import ASGIApp, Receive, Scope, Send

from ..db import connect
from ..i18n import N_, tr

ALGO = "pbkdf2_sha256"
ITERATIONS = 600_000
MAX_ITERATIONS = 5_000_000      # mã băm hỏng / sửa tay không được bắt máy chủ tính quá lâu
MIN_LENGTH = 4
MAX_LENGTH = 128
TOKEN_TTL = 12 * 3600           # giây không dùng thì vé hết hạn
MAX_FAILS = 5
FAIL_COOLDOWN = 30              # giây tạm khoá sau MAX_FAILS lần sai
CACHE_SECONDS = 5
HEADER = "x-notebook-key"
QUERY = "unlock"
LOCKED_MESSAGE = N_("Notebook này đang khoá. Hãy nhập mật khẩu để mở.")

_HASH_RE = re.compile(r"^pbkdf2_sha256\$(\d{3,7})\$([A-Za-z0-9+/]{16,88}={0,2})\$([A-Za-z0-9+/]{40,88}={0,2})$")


# ------------------------------------------------------------------ mật khẩu

def _norm(password: str) -> bytes:
    # Bộ gõ tiếng Việt có thể gửi chữ có dấu dạng dựng sẵn hoặc tổ hợp: chuẩn hoá để cùng một mật khẩu
    # gõ bằng Unikey / EVKey / bàn phím điện thoại đều khớp.
    return unicodedata.normalize("NFC", password).encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", _norm(password), salt, ITERATIONS)
    return f"{ALGO}${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str | None) -> bool:
    m = _HASH_RE.match(stored or "")
    if not m or int(m.group(1)) > MAX_ITERATIONS:
        return False
    try:
        salt = base64.b64decode(m.group(2), validate=True)
        expected = base64.b64decode(m.group(3), validate=True)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", _norm(password), salt, int(m.group(1)), dklen=len(expected))
    return hmac.compare_digest(digest, expected)


# ------------------------------------------------------------------ vé mở khoá

_lock = threading.Lock()
_tokens: dict[str, tuple[str, float]] = {}       # vé -> (notebook_id, hết hạn lúc)
_fails: dict[str, tuple[int, float]] = {}        # notebook_id -> (số lần sai, tạm khoá tới lúc)


def issue(notebook_id: str) -> str:
    token = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _lock:
        for k in [k for k, (_, exp) in _tokens.items() if exp < now]:
            del _tokens[k]
        _tokens[token] = (notebook_id, now + TOKEN_TTL)
    return token


def _split(tokens: str | None) -> list[str]:
    """Giao diện gửi các vé đang giữ, cách nhau bằng dấu phẩy (thường 0 - 1 vé)."""
    return [t.strip() for t in (tokens or "").split(",")[:20] if t.strip()]


def check(notebook_id: str, tokens: str | None) -> bool:
    """Có vé còn hạn của đúng notebook này (mỗi lần dùng được gia hạn thêm TOKEN_TTL)."""
    now = time.monotonic()
    with _lock:
        for token in _split(tokens):
            item = _tokens.get(token)
            if item is None:
                continue
            if item[1] < now:
                del _tokens[token]
                continue
            if item[0] == notebook_id:  # id notebook không bí mật; vé thì đã tra bằng khoá dict
                _tokens[token] = (notebook_id, now + TOKEN_TTL)
                return True
    return False


def revoke(notebook_id: str, tokens: str | None) -> None:
    """Huỷ các vé (trong danh sách gửi lên) thuộc notebook này."""
    with _lock:
        for token in _split(tokens):
            item = _tokens.get(token)
            if item is not None and item[0] == notebook_id:
                del _tokens[token]


def revoke_notebook(notebook_id: str) -> None:
    with _lock:
        for k in [k for k, (nb, _) in _tokens.items() if nb == notebook_id]:
            del _tokens[k]


def retry_after(notebook_id: str) -> int:
    """Số giây còn phải chờ sau khi sai quá nhiều lần (0 = được thử)."""
    with _lock:
        _, until = _fails.get(notebook_id, (0, 0.0))
    left = until - time.monotonic()
    return int(left) + 1 if left > 0 else 0


def record_failure(notebook_id: str) -> None:
    with _lock:
        count, _ = _fails.get(notebook_id, (0, 0.0))
        count += 1
        if count >= MAX_FAILS:
            _fails[notebook_id] = (0, time.monotonic() + FAIL_COOLDOWN)
        else:
            _fails[notebook_id] = (count, 0.0)


def record_success(notebook_id: str) -> None:
    with _lock:
        _fails.pop(notebook_id, None)


def reset() -> None:
    """Xoá mọi vé / bộ đếm sai (dùng cho test)."""
    with _lock:
        _tokens.clear()
        _fails.clear()
    invalidate()


# ------------------------------------------------------------------ notebook nào đang có mật khẩu

_protected: set[str] | None = None
_protected_at = 0.0


def invalidate() -> None:
    global _protected
    with _lock:
        _protected = None


def protected_ids() -> set[str]:
    """Các notebook có mật khẩu (nhớ tạm 5 giây; đổi mật khẩu qua API thì làm mới ngay)."""
    global _protected, _protected_at
    with _lock:
        if _protected is not None and time.monotonic() - _protected_at < CACHE_SECONDS:
            return _protected
    conn = connect()
    try:
        ids = {r[0] for r in conn.execute("SELECT id FROM notebooks WHERE password_hash IS NOT NULL")}
    finally:
        conn.close()
    with _lock:
        _protected, _protected_at = ids, time.monotonic()
    return ids


# ------------------------------------------------------------------ chặn API của notebook đang khoá

_NOTEBOOK_PATH = re.compile(r"^/api/notebooks/([^/]+)(/.*)?$")
# Đường dẫn theo đối tượng con -> câu SQL tìm notebook chứa nó.
_ENTITY_PATHS = (
    (re.compile(r"^/api/sources/([^/]+)"), "SELECT notebook_id FROM sources WHERE id = ?"),
    (re.compile(r"^/api/notes/([^/]+)"), "SELECT notebook_id FROM notes WHERE id = ?"),
    (re.compile(r"^/api/messages/([^/]+)"), "SELECT notebook_id FROM messages WHERE id = ?"),
    (re.compile(r"^/api/chunks/([^/]+)"), "SELECT notebook_id FROM chunks WHERE id = ?"),
)
# Không cần vé: mở khoá / khoá lại / đổi mật khẩu (tự kiểm tra mật khẩu hiện tại), ghim (chỉ đổi thứ tự danh sách).
_OPEN_SUBPATHS = {"/unlock", "/lock", "/password", "/pin"}


def _may_guard(path: str) -> bool:
    return path.startswith(("/api/notebooks/", "/api/sources/", "/api/notes/", "/api/messages/", "/api/chunks/"))


def guarded_notebook(method: str, path: str) -> str | None:
    """Notebook có mật khẩu mà request này cần vé mở khoá; None nếu không cần."""
    protected = protected_ids()
    if not protected:
        return None
    m = _NOTEBOOK_PATH.match(path)
    if m:
        nb_id, sub = m.group(1), m.group(2) or ""
        # GET /api/notebooks/{id}: chỉ tên + biểu tượng (mô tả bị ẩn khi chưa mở khoá) để hiện màn hình khoá.
        if nb_id == "import" or sub in _OPEN_SUBPATHS or (not sub and method in ("GET", "HEAD")):
            return None
        return nb_id if nb_id in protected else None
    for rx, sql in _ENTITY_PATHS:
        m = rx.match(path)
        if m:
            conn = connect()
            try:
                row = conn.execute(sql, (m.group(1),)).fetchone()
            finally:
                conn.close()
            return row[0] if row is not None and row[0] in protected else None
    return None


def token_from_scope(scope: Scope) -> str | None:
    for k, v in scope.get("headers", []):
        if k.decode("latin-1").lower() == HEADER:
            return v.decode("latin-1").strip() or None
    if scope.get("method") in ("GET", "HEAD"):
        qs = parse_qs(scope.get("query_string", b"").decode("latin-1"))
        values = qs.get(QUERY)
        if values:
            return values[0].strip() or None
    return None


class NotebookLockMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and _may_guard(scope.get("path", "")):
            nb_id = await anyio.to_thread.run_sync(guarded_notebook, scope.get("method", "GET"), scope["path"])
            if nb_id is not None and not check(nb_id, token_from_scope(scope)):
                body = json.dumps({"detail": tr(LOCKED_MESSAGE), "locked": True}, ensure_ascii=False).encode("utf-8")
                await send({
                    "type": "http.response.start",
                    "status": 423,
                    "headers": [(b"content-type", b"application/json; charset=utf-8"),
                                (b"content-length", str(len(body)).encode()),
                                (b"cache-control", b"no-store")],
                })
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


__all__ = ["HEADER", "LOCKED_MESSAGE", "MAX_LENGTH", "MIN_LENGTH", "NotebookLockMiddleware", "check",
           "hash_password", "invalidate", "issue", "protected_ids", "record_failure", "record_success",
           "reset", "retry_after", "revoke", "revoke_notebook", "verify_password"]
