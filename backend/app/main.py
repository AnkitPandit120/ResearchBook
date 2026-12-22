"""Điểm vào FastAPI.

Chạy: (trong thư mục backend)  py -m uvicorn app.main:app --port 8000
"""

from __future__ import annotations

import logging
import mimetypes
import os

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .config import FRONTEND_DIST, settings
from .db import connect, migrate
from .routers import backup, chat, embedding_settings, notebooks, notes, retrieval, sources, studio
from .routers import settings as settings_router
from .routers import addons as addons_router
from .routers import system as system_router
from .routers import whatsnew as whatsnew_router
from .routers import remote as remote_router
from .routers import folders as folders_router
from .routers import storage as storage_router
from .routers import templates as templates_router
from .i18n import LangMiddleware, tr
from .schemas import Health
from .security import LocalOnlyMiddleware
from .services import festive_logos, ingestion, report, system
from .services.notebook_lock import NotebookLockMiddleware


# Giữ nhật ký gần đây trong bộ nhớ cho tệp báo lỗi (Cài đặt → Giới thiệu), mọi cách chạy.
report.install_log_buffer()

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    # Bản mới chạy lần đầu trên dữ liệu của bản cũ: chụp database trước khi migration đổi cấu trúc.
    from .services import backup as backup_service

    backup_service.before_update()
    migrate()
    backup_service.mark_version()
    # Gỡ các mục ở Cài đặt → Bộ cài đã hẹn gỡ (lúc đó thư viện đang được dùng) - trước khi có gì nạp chúng.
    from .services import addons

    try:
        addons.process_pending()
    except Exception:  # noqa: BLE001 - không được làm hỏng khởi động
        logging.getLogger("researchbook").exception("Không gỡ được mục đã hẹn")  # i18n-ignore (log)
    # Vừa cập nhật lên phiên bản mới: dọn rác của bản cũ (chạy nền, mỗi phiên bản một lần).
    from .services import cleanup

    cleanup.start()
    ingestion.start()
    # Nhúng vector các đoạn còn thiếu (nếu có key embedding) - chạy nền, không chặn khởi động.
    from .retrieval.embedding import embed_in_background

    embed_in_background()
    # Bộ chạy trên máy (E5 Small, BGE-M3, Granite, bộ xếp hạng lại) KHÔNG tự tải: chỉ cài khi người dùng bấm ở
    # Cài đặt → Bộ cài (services/addons.py).
    # Đã bật "Mở từ điện thoại": mở cổng HTTPS cho điện thoại (services/remote_server.py).
    from .services import remote_server

    await remote_server.start(app)
    try:
        yield
    finally:
        await remote_server.stop()
        ingestion.stop()
        from .providers.registry import _registry

        if _registry is not None:
            await _registry.aclose()  # đóng kết nối của các nhà cung cấp AI


class UTF8JSONResponse(JSONResponse):
    # Ghi rõ charset: một số client (vd. PowerShell 5.1) mặc định đọc Latin-1
    # nếu thiếu, làm hỏng chữ tiếng Việt.
    media_type = "application/json; charset=utf-8"


app = FastAPI(
    title="ResearchBook API",
    version=__version__,
    lifespan=lifespan,
    default_response_class=UTF8JSONResponse,
)

# Notebook có mật khẩu: chặn mọi API đọc / sửa nội dung khi chưa mở khoá (lớp trong cùng, chạy sau
# kiểm tra Host / CSRF của LocalOnlyMiddleware).
app.add_middleware(NotebookLockMiddleware)
# Chỉ cần cho chế độ dev (Vite ở cổng 5173). Ở chế độ start.bat, frontend được
# phục vụ cùng cổng nên không cần CORS.
if os.environ.get("RESEARCHBOOK_DEV") == "1":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
# Chặn trang web lạ trong trình duyệt gọi API (CSRF, DNS rebinding), giới hạn body, header bảo mật.
app.add_middleware(LocalOnlyMiddleware)
# Ngôn ngữ giao diện (header X-RB-Lang): lớp ngoài cùng để cả lỗi của các lớp trên cũng được dịch.
app.add_middleware(LangMiddleware)


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    return UTF8JSONResponse(
        status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers
    )


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError):
    # Trả thông báo lỗi gọn, dễ hiển thị trên giao diện.
    # (Không trả nguyên exc.errors() vì trường "ctx" có thể chứa object
    # Exception không chuyển được sang JSON.)
    errors = [
        {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", ""))} for e in exc.errors()
    ]
    msg = errors[0]["msg"] if errors else tr("Dữ liệu không hợp lệ")
    msg = msg.removeprefix("Value error, ")
    return UTF8JSONResponse(status_code=422, content={"detail": msg, "errors": errors})


def restart_needed() -> bool:
    """Mã nguồn trên ổ đĩa mới hơn bản đang chạy (vừa cập nhật mà chưa chạy lại start.bat): giao
    diện mới có thể gọi API mà máy chủ cũ chưa có -> báo cần cập nhật (services/system.py)."""
    return bool(system.status()["update_available"])


@app.get("/api/health", response_model=Health, tags=["system"])
def health():
    conn = connect()
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        conn.execute("SELECT 1 FROM notebooks LIMIT 1")
    finally:
        conn.close()
    return Health(status="ok", version=__version__, schema_version=version, database="ok",
                  restart_needed=restart_needed())


app.include_router(notebooks.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(retrieval.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(notes.router, prefix="/api")
app.include_router(studio.router, prefix="/api")
app.include_router(backup.router, prefix="/api")
app.include_router(embedding_settings.router, prefix="/api")
app.include_router(settings_router.router, prefix="/api")
app.include_router(system_router.router, prefix="/api")
app.include_router(addons_router.router, prefix="/api")
app.include_router(whatsnew_router.router, prefix="/api")
app.include_router(remote_router.router, prefix="/api")
app.include_router(folders_router.router, prefix="/api")
app.include_router(storage_router.router, prefix="/api")
app.include_router(templates_router.router, prefix="/api")


@app.get("/holiday-logos/{name}", include_in_schema=False)
def holiday_logo(name: str):
    """Hình của bộ logo theo dịp lễ (Cài đặt → Bộ cài). Ngoài /api như mọi tệp giao diện: màn hình đăng nhập trên điện
    thoại cũng tải được. Chưa cài: 404, giao diện dùng logo mặc định."""
    file = festive_logos.path(name)
    if file is None:
        return UTF8JSONResponse(status_code=404, content={"detail": tr("Không tìm thấy")})
    return FileResponse(file, media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})

# ----- Phục vụ frontend đã build (frontend/dist) -----
# Một số bản Python (và máy Windows thiếu khai báo trong registry) không biết các đuôi này, sẽ gửi
# kiểu application/octet-stream. Khai báo rõ để ảnh và font luôn có kiểu đúng.
for _type, _ext in (("image/webp", ".webp"), ("font/woff2", ".woff2"), ("font/woff", ".woff")):
    mimetypes.add_type(_type, _ext)

if (FRONTEND_DIST / "index.html").is_file():
    if (FRONTEND_DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    # index.html và ảnh trong public/ (logo, ảnh Giới thiệu) KHÔNG có mã băm trong tên: bắt trình duyệt
    # hỏi lại máy chủ mỗi lần (304 nếu chưa đổi, rất nhẹ) để bản cập nhật hiện ngay, không kẹt bản cũ.
    # File trong /assets có mã băm trong tên nên vẫn được cache bình thường.
    NO_STALE = {"Cache-Control": "no-cache"}

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return UTF8JSONResponse(status_code=404, content={"detail": tr("Không tìm thấy")})
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate, headers=NO_STALE)
        # Mọi đường dẫn khác trả về index.html để React Router xử lý.
        return FileResponse(FRONTEND_DIST / "index.html", headers=NO_STALE)
