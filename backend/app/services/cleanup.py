"""Dọn rác của phiên bản cũ - chạy một lần sau mỗi lần cập nhật (lúc máy chủ khởi động).

Để cập nhật không làm ResearchBook "phình" dần:
- Thư viện Python mồ côi (bản cài bằng npm): thư viện không còn ai cần - không thuộc thư viện lõi (requirements.txt và
  các thư viện chúng cần), cũng không phải thư viện của bộ cài thêm đang cài. Vd. bản <= 1.8.2 cài kèm bộ đọc hiểu cả
  huggingface_hub, hf_xet, protobuf... (~25 MB) mà khi chạy không dùng. Chạy từ thư mục mã nguồn (start.bat) thì KHÔNG
  gỡ thư viện: môi trường của người phát triển còn công cụ kiểm thử, công cụ riêng.
- Phần thừa của bộ cài thêm đã cài từ bản cũ (thư mục test, công cụ cho người phát triển - addons._prune).
- Thư mục không còn dùng: phần chạy (runtime) của GitHub Copilot cũ (~200 MB), thư mục tạm.
- Cơ sở dữ liệu: nếu có nhiều chỗ trống (vd. vừa xoá vector bản mã hoá cũ sau khi đọc lại) thì nén lại (VACUUM).

Đánh dấu đã dọn cho phiên bản nào trong <thư mục dữ liệu>/addons/cleaned.txt: mỗi phiên bản chỉ dọn một lần.
"""

from __future__ import annotations

import logging
import shutil
import sqlite3
import sys
import threading
from importlib import metadata
from pathlib import Path

from .. import __version__
from ..config import BACKEND_DIR, HOME_DIR, settings

log = logging.getLogger("researchbook.cleanup")

MB = 1024 * 1024
VACUUM_MIN_FREE = 32 * MB      # nén database khi chỗ trống >= chừng này
VACUUM_MIN_SHARE = 0.2         # ... và chiếm >= 20% kích thước tệp
KEEP = {"pip", "setuptools", "wheel", "uv"}


def _marker() -> Path:
    d = settings.data_dir / "addons"
    d.mkdir(parents=True, exist_ok=True)
    return d / "cleaned.txt"


def _already_done() -> bool:
    try:
        return _marker().read_text(encoding="utf-8").strip() == __version__
    except OSError:
        return False


def orphan_packages() -> list[str]:
    """Thư viện đã cài mà không ai cần (tên chuẩn hoá). Chỉ dùng cho bản cài bằng npm."""
    from . import addons

    keep = set(KEEP) | addons._closure(addons._requirement_specs(BACKEND_DIR / "requirements.txt"))
    for a in addons.ADDONS:
        if addons._packages_ready(a):
            keep |= set(addons._requirement_names(BACKEND_DIR / a.requirements))
    orphans = sorted(addons._installed_names() - keep)
    # Thư viện đang được nạp trong máy chủ (Windows khoá tệp) thì để lần sau.
    return [n for n in orphans if n.replace("-", "_") not in sys.modules]


def _stale_dirs() -> list[Path]:
    dirs = [settings.data_dir / "copilot", BACKEND_DIR / ".venv" / "copilot-runtime"]
    if HOME_DIR is not None:
        dirs.append(HOME_DIR / "copilot-runtime")
        dirs += [p for p in HOME_DIR.glob("tmp-*") if p.is_dir()]
    return [d for d in dirs if d.exists()]


def compact_database(conn: sqlite3.Connection | None = None) -> int:
    """VACUUM khi có nhiều chỗ trống. Trả về số byte lấy lại được (0 = không cần)."""
    from ..db import connect

    own = conn is None
    conn = conn or connect()
    try:
        page = conn.execute("PRAGMA page_size").fetchone()[0]
        free = conn.execute("PRAGMA freelist_count").fetchone()[0] * page
        total = conn.execute("PRAGMA page_count").fetchone()[0] * page
        if free < VACUUM_MIN_FREE or free < total * VACUUM_MIN_SHARE:
            return 0
        conn.execute("VACUUM")
        log.info("Đã nén database, lấy lại %d MB", free // MB)
        return free
    finally:
        if own:
            conn.close()


def run_after_update() -> None:
    """Chạy lúc khởi động (luồng nền): dọn một lần cho mỗi phiên bản. RESEARCHBOOK_NO_CLEANUP=1 để tắt (bộ test)."""
    import os

    if os.environ.get("RESEARCHBOOK_NO_CLEANUP") or _already_done():
        return
    from . import addons

    freed = 0
    try:
        if HOME_DIR is not None:
            names = orphan_packages()
            if names:
                size = sum(addons._dist_size(n) for n in names)
                addons._pip(["uninstall", *names])
                freed += size
                log.info("Đã gỡ %d thư viện không còn dùng: %s", len(names), ", ".join(names))
        if HOME_DIR is not None:  # thư mục mã nguồn: không sửa môi trường của người phát triển
            done: set[str] = set()   # các bộ đọc hiểu dùng chung thư viện: mỗi bộ thư viện cắt một lần
            for a in addons.ADDONS:
                if a.requirements not in done and addons._packages_ready(a):
                    done.add(a.requirements)
                    freed += addons._prune(a)
        for d in _stale_dirs():
            size = addons._dir_size(d) if d.is_dir() else 0
            shutil.rmtree(d, ignore_errors=True)
            freed += size
            log.info("Đã xoá thư mục không còn dùng: %s", d)
        freed += compact_database()
    except Exception:  # noqa: BLE001 - dọn dẹp không được làm hỏng ResearchBook; lần sau thử lại
        log.exception("Chưa dọn xong rác của phiên bản cũ")
        return
    try:
        _marker().write_text(__version__, encoding="utf-8")
    except OSError:
        pass
    if freed:
        log.info("Dọn sau cập nhật: lấy lại khoảng %d MB", freed // MB)


def start() -> None:
    threading.Thread(target=run_after_update, daemon=True, name="cleanup").start()


__all__ = ["compact_database", "orphan_packages", "run_after_update", "start"]
