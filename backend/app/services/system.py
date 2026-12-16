"""Tắt / cập nhật ResearchBook ngay trên giao diện.

Cách hoạt động (khi chạy bằng start.bat / dev.bat):
- scripts/launcher.py đặt biến RESEARCHBOOK_CONTROL = đường dẫn một "tệp lệnh" tạm và
  RESEARCHBOOK_MODE = "start" | "dev" cho máy chủ.
- Bấm "Tắt" / "Cập nhật": máy chủ ghi "shutdown" / "restart" vào tệp lệnh rồi tự tắt êm (đóng kết
  nối, dừng xử lý nền). Launcher thấy tệp lệnh thì dừng nốt mọi tiến trình con:
    shutdown -> thoát mã 0: start.bat kết thúc, cửa sổ đóng lại.
    restart  -> thoát mã 75: start.bat chạy lại launcher (cài thư viện mới / build lại giao diện
                nếu cần) rồi mở lại máy chủ với mã nguồn mới.

"Có bản cập nhật" = mã nguồn trên ổ đĩa mới hơn bản đang chạy: mã backend (.py, migration, mẫu
.md, requirements) hay launcher đã đổi sau lúc máy chủ khởi động, hoặc mã giao diện mới hơn bản
build trong frontend/dist (cần build lại). Ví dụ: vừa chép đè bản ResearchBook mới vào thư mục.
"""

from __future__ import annotations

import logging
import os
import signal
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .. import __version__
from ..config import BACKEND_DIR, ROOT_DIR

log = logging.getLogger("researchbook.system")

APP_DIR = BACKEND_DIR / "app"
FRONTEND_DIR = ROOT_DIR / "frontend"
CONTROL_ENV = "RESEARCHBOOK_CONTROL"
MODE_ENV = "RESEARCHBOOK_MODE"
ACTIONS = ("shutdown", "restart")
STOP_DELAY = 0.4  # giây: chờ phản hồi HTTP gửi xong rồi mới tắt
CACHE_SECONDS = 5

# Mỗi lần máy chủ khởi động có một mã riêng: giao diện chờ mã đổi để biết bản mới đã chạy.
INSTANCE = uuid.uuid4().hex[:12]
STARTED_AT = time.time()

_BACKEND_SUFFIXES = (".py", ".sql", ".json", ".md")
_FRONTEND_INPUTS = ("src", "public", "index.html", "package.json", "package-lock.json", "vite.config.ts")


def _newest(paths: list[Path], suffixes: tuple[str, ...] | None = None) -> int:
    newest = 0
    for base in paths:
        files = base.rglob("*") if base.is_dir() else [base]
        for p in files:
            if "__pycache__" in p.parts or "node_modules" in p.parts:
                continue
            if suffixes and p.suffix not in suffixes:
                continue
            try:
                if p.is_file():
                    newest = max(newest, p.stat().st_mtime_ns)
            except OSError:
                pass
    return newest


def backend_stamp() -> int:
    """Lần sửa mới nhất của mã cần khởi động lại máy chủ mới có hiệu lực."""
    return max(
        _newest([APP_DIR], _BACKEND_SUFFIXES),
        _newest(list(BACKEND_DIR.glob("requirements*.txt"))),
        _newest([ROOT_DIR / "scripts"], (".py",)),
        _newest(list(ROOT_DIR.glob("*.bat"))),
    )


def frontend_stamp() -> int:
    return _newest([FRONTEND_DIR / n for n in _FRONTEND_INPUTS] + list(FRONTEND_DIR.glob("tsconfig*.json")))


_STARTED_STAMP = backend_stamp()
_cache: dict[str, Any] = {"at": 0.0, "value": None}


def mode() -> str:
    """start: chạy bằng start.bat | dev: dev.bat (hot reload) | manual: tự chạy uvicorn."""
    return os.environ.get(MODE_ENV, "").strip() or "manual"


def managed() -> bool:
    """Có launcher (start.bat / dev.bat) đứng sau để tắt hẳn / khởi động lại không."""
    return bool(os.environ.get(CONTROL_ENV, "").strip())


def restart_needed() -> bool:
    """Mã backend / launcher trên ổ đĩa mới hơn bản đang chạy."""
    return backend_stamp() > _STARTED_STAMP


def frontend_outdated() -> bool:
    """Mã giao diện mới hơn bản build (frontend/dist). Ở chế độ dev, Vite dùng thẳng mã nguồn."""
    if mode() == "dev" or not (FRONTEND_DIR / "src").is_dir():
        return False
    index = FRONTEND_DIR / "dist" / "index.html"
    try:
        built = index.stat().st_mtime_ns
    except OSError:
        return True
    return frontend_stamp() > built


def update_reasons() -> list[str]:
    reasons = []
    if restart_needed():
        reasons.append("Có bản ResearchBook mới")
    if frontend_outdated() and not reasons:
        reasons.append("Giao diện có bản mới")
    return reasons


def status(fresh: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if fresh or _cache["value"] is None or now - _cache["at"] > CACHE_SECONDS:
        reasons = update_reasons()
        _cache["value"] = {"update_available": bool(reasons), "reasons": reasons}
        _cache["at"] = now
    return {
        "version": __version__,
        "instance": INSTANCE,
        "started_at": STARTED_AT,
        "mode": mode(),
        "managed": managed(),
        "can_restart": managed(),
        "busy": _requested["action"],
        **_cache["value"],
    }


# ------------------------------------------------------------------ tắt / khởi động lại

_server: Any = None  # uvicorn.Server (đăng ký trong app/__main__.py)
_requested: dict[str, str | None] = {"action": None}
_lock = threading.Lock()


def register_server(server: Any) -> None:
    global _server
    _server = server


class ControlError(RuntimeError):
    """Không thực hiện được yêu cầu (đang tắt dở, hoặc không chạy bằng start.bat)."""


def request(action: str) -> str:
    """Ghi lệnh cho launcher rồi hẹn tắt máy chủ. Trả về thông báo cho giao diện."""
    if action not in ACTIONS:
        raise ValueError(action)
    with _lock:
        if _requested["action"]:
            raise ControlError("ResearchBook đang tắt / khởi động lại, hãy đợi vài giây.")
        control = os.environ.get(CONTROL_ENV, "").strip()
        if action == "restart" and not control:
            raise ControlError(
                "ResearchBook đang chạy theo cách không tự khởi động lại được. Hãy tắt rồi mở lại ResearchBook "
                "để dùng bản mới.")
        if control:
            try:
                Path(control).write_text(action, encoding="utf-8")
            except OSError as exc:
                raise ControlError("Không tắt / khởi động lại được ResearchBook. Hãy thử lại sau ít giây.") from exc
        _requested["action"] = action
    log.warning("Nhận lệnh %s từ giao diện", "tắt" if action == "shutdown" else "khởi động lại để cập nhật")
    timer = threading.Timer(STOP_DELAY, _stop_server)
    timer.daemon = True
    timer.start()
    if action == "restart":
        return "Đang khởi động lại để cập nhật ResearchBook…"
    return "Đang tắt ResearchBook…"


def _stop_server() -> None:
    """Tắt êm máy chủ: uvicorn đóng kết nối, chạy phần dọn dẹp (dừng xử lý nền, Copilot...)."""
    if _server is not None:
        _server.should_exit = True
        return
    if mode() == "dev":
        return  # uvicorn --reload: launcher dừng cả tiến trình giám sát lẫn Vite
    signal.raise_signal(signal.SIGINT)  # tự chạy uvicorn: dừng như khi bấm Ctrl+C


def _reset_for_tests() -> None:
    _requested["action"] = None
    _cache["value"] = None


__all__ = ["ACTIONS", "CONTROL_ENV", "ControlError", "INSTANCE", "MODE_ENV", "backend_stamp", "frontend_outdated",
           "managed", "mode", "register_server", "request", "restart_needed", "status"]
