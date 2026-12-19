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

Bản cài bằng npm (lệnh rsbook, RESEARCHBOOK_MODE = "npm"): "có bản cập nhật" = trên npm có phiên bản mới hơn
(hỏi registry ~6 giờ một lần, chạy nền, không làm chậm giao diện). Bấm "Cập nhật": máy chủ ghi "update" vào tệp
lệnh rồi tự tắt; launcher thoát mã 76, rsbook cài bản mới bằng npm rồi chạy lại (dữ liệu ở ~/.researchbook
không bị đụng tới).
"""

from __future__ import annotations

import logging
import os
import re
import signal
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .. import __version__
from ..config import BACKEND_DIR, ROOT_DIR
from ..i18n import N_, tr

log = logging.getLogger("researchbook.system")

APP_DIR = BACKEND_DIR / "app"
FRONTEND_DIR = ROOT_DIR / "frontend"
CONTROL_ENV = "RESEARCHBOOK_CONTROL"
MODE_ENV = "RESEARCHBOOK_MODE"
ACTIONS = ("shutdown", "restart", "update")
NPM_PACKAGE = "researchbook"
REGISTRY = "https://registry.npmjs.org"   # đổi được bằng RESEARCHBOOK_REGISTRY (máy dùng registry riêng)
CHECK_SECONDS = 6 * 3600                  # hỏi npm có bản mới chừng này giây một lần
CHECK_TIMEOUT = 8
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


# ------------------------------------------------------------------ bản mới trên npm


def version_tuple(v: str) -> tuple[int, ...]:
    """"1.8" -> (1, 8, 0); "1.10.2-beta" -> (1, 10, 2)."""
    nums = [int(x) for x in re.findall(r"\d+", (v or "").split("-")[0])[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(candidate: str | None, current: str = __version__) -> bool:
    return bool(candidate) and version_tuple(candidate) > version_tuple(current)  # type: ignore[arg-type]


_latest: dict[str, Any] = {"at": None, "version": None, "checking": False}


def _fetch_latest() -> None:
    import httpx

    base = (os.environ.get("RESEARCHBOOK_REGISTRY") or REGISTRY).rstrip("/")
    version = None
    try:
        with httpx.Client(timeout=CHECK_TIMEOUT, follow_redirects=True) as client:
            resp = client.get(f"{base}/{NPM_PACKAGE}/latest", headers={"Accept": "application/json"})
        if resp.status_code == 200:
            raw = resp.json().get("version")
            version = raw if isinstance(raw, str) and re.fullmatch(r"\d+\.\d+(\.\d+)?([-+][\w.]+)?", raw) else None
    except Exception as exc:  # noqa: BLE001 - mất mạng: thử lại lần sau, không báo lỗi
        log.debug("Không kiểm tra được bản mới trên npm: %s", exc)
    with _lock:
        if version:
            _latest["version"] = version
        _latest["at"] = time.monotonic()
        _latest["checking"] = False


def latest_version(fresh: bool = False) -> str | None:
    """Phiên bản mới nhất trên npm (chỉ bản cài bằng npm). fresh: hỏi ngay (người dùng vừa rê chuột / bấm cập
    nhật); còn lại hỏi nền khi đã quá CHECK_SECONDS."""
    if mode() != "npm":
        return None
    with _lock:
        due = _latest["at"] is None or time.monotonic() - _latest["at"] > CHECK_SECONDS
        start = (fresh or due) and not _latest["checking"]
        if start:
            _latest["checking"] = True
    if start:
        if fresh:
            _fetch_latest()
        else:
            threading.Thread(target=_fetch_latest, daemon=True, name="update-check").start()
    return _latest["version"]


def update_reasons(fresh: bool = False) -> list[tuple[str, dict[str, str]]]:
    """[(câu tiếng Việt gốc, biến)]: được lưu đệm chung cho mọi người xem nên dịch lúc trả về (status())."""
    if mode() == "npm":
        latest = latest_version(fresh)
        if not is_newer(latest):
            return []
        return [(N_("Có bản {version} mới"), {"version": _short(latest)})]  # type: ignore[arg-type]
    reasons: list[tuple[str, dict[str, str]]] = []
    if restart_needed():
        reasons.append((N_("Có bản ResearchBook mới"), {}))
    if frontend_outdated() and not reasons:
        reasons.append((N_("Giao diện có bản mới"), {}))
    return reasons


def _short(v: str) -> str:
    """"1.9.0" -> "1.9" (giống cách hiện phiên bản trên giao diện)."""
    return re.sub(r"\.0$", "", v) if re.fullmatch(r"\d+\.\d+\.0", v) else v


def status(fresh: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if fresh or _cache["value"] is None or now - _cache["at"] > CACHE_SECONDS:
        reasons = update_reasons(fresh)
        latest = _latest["version"] if mode() == "npm" else None
        _cache["value"] = {"update_available": bool(reasons), "reasons": reasons,
                           "latest_version": _short(latest) if latest else None}
        _cache["at"] = now
    return {
        "version": __version__,
        "instance": INSTANCE,
        "started_at": STARTED_AT,
        "mode": mode(),
        "managed": managed(),
        "can_restart": managed(),
        "busy": _requested["action"],
        "update_kind": "npm" if mode() == "npm" else "restart",
        **_cache["value"],
        "reasons": [tr(text, **args) for text, args in _cache["value"]["reasons"]],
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
            raise ControlError(tr("ResearchBook đang tắt / khởi động lại, hãy đợi vài giây."))
        control = os.environ.get(CONTROL_ENV, "").strip()
        if action == "update" and mode() != "npm":
            raise ControlError(tr("Bản này cập nhật bằng cách khởi động lại."))
        if action in ("restart", "update") and not control:
            raise ControlError(tr(
                "ResearchBook đang chạy theo cách không tự khởi động lại được. Hãy tắt rồi mở lại ResearchBook "
                "để dùng bản mới."))
        if control:
            try:
                Path(control).write_text(action, encoding="utf-8")
            except OSError as exc:
                raise ControlError(tr("Không tắt / khởi động lại được ResearchBook. Hãy thử lại sau ít giây.")) from exc
        _requested["action"] = action
    log.warning("Nhận lệnh %s từ giao diện", {"shutdown": "tắt", "restart": "khởi động lại để cập nhật",
                                              "update": "tải bản mới"}[action])
    timer = threading.Timer(STOP_DELAY, _stop_server)
    timer.daemon = True
    timer.start()
    if action == "restart":
        return tr("Đang khởi động lại để cập nhật ResearchBook…")
    if action == "update":
        return tr("Đang tải bản mới của ResearchBook…")
    return tr("Đang tắt ResearchBook…")


def _stop_server() -> None:
    """Tắt êm máy chủ: uvicorn đóng kết nối, chạy phần dọn dẹp (dừng xử lý nền...)."""
    if _server is not None:
        _server.should_exit = True
        return
    if mode() == "dev":
        return  # uvicorn --reload: launcher dừng cả tiến trình giám sát lẫn Vite
    signal.raise_signal(signal.SIGINT)  # tự chạy uvicorn: dừng như khi bấm Ctrl+C


def _reset_for_tests() -> None:
    _requested["action"] = None
    _cache["value"] = None
    _latest.update({"at": None, "version": None, "checking": False})


__all__ = ["ACTIONS", "CONTROL_ENV", "ControlError", "INSTANCE", "MODE_ENV", "backend_stamp", "frontend_outdated",
           "is_newer", "latest_version", "managed", "mode", "register_server", "request", "restart_needed", "status",
           "version_tuple"]
