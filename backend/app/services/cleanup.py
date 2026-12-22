"""Dọn rác của phiên bản cũ - chạy một lần sau mỗi lần cập nhật (lúc máy chủ khởi động).

Để cập nhật không làm ResearchBook "phình" dần:
- Thư viện Python mồ côi (bản cài bằng npm): thư viện không còn ai cần - không thuộc thư viện lõi (requirements.txt và
  các thư viện chúng cần), cũng không phải thư viện của bộ cài thêm đang cài. Vd. bản <= 1.8.2 cài kèm bộ đọc hiểu cả
  huggingface_hub, hf_xet, protobuf... (~25 MB) mà khi chạy không dùng. Chạy từ thư mục mã nguồn (start.bat) thì KHÔNG
  gỡ thư viện: môi trường của người phát triển còn công cụ kiểm thử, công cụ riêng.
- Phần thừa của bộ cài thêm đã cài từ bản cũ (thư mục test, công cụ cho người phát triển - addons._prune).
- Thư mục không còn dùng: phần chạy (runtime) của GitHub Copilot cũ (~200 MB), thư mục tạm.
- Cơ sở dữ liệu: nếu có nhiều chỗ trống (vd. vừa xoá vector bản mã hoá cũ sau khi đọc lại) thì nén lại (VACUUM).
- Mô hình bản 1.9.10 tự tải lúc khởi động (BGE-M3 ~560 MB, Granite ~118 MB - người dùng không hề chọn): xoá các mô
  hình không sổ tay nào chọn, không phải bộ mặc định / bộ cho sổ tay mới, không phải bộ xếp hạng lại đang bật. Mô hình
  được giữ thì hiện "Đã cài" ở Cài đặt → Bộ cài. CHỈ MỘT LẦN (đánh dấu riêng onnx-cleaned.txt): từ bản này mô hình chỉ
  có khi người dùng tự cài, các lần cập nhật sau không được xoá.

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
        if a.requirements and addons._packages_ready(a):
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


def _onnx_marker() -> Path:
    return _marker().with_name("onnx-cleaned.txt")


def _kept_onnx_models() -> set[str]:
    """Mã các mô hình ONNX đang được dùng / chọn: sổ tay tự chọn, bộ mặc định, bộ cho sổ tay mới, bộ xếp hạng lại."""
    from ..db import connect
    from ..retrieval import choice, onnx_models
    from .ai_config import load_new_notebook_embedding, load_rerank

    conn = connect()
    try:
        specs = {r[0] for r in conn.execute(
            "SELECT DISTINCT embedding FROM notebooks WHERE embedding IS NOT NULL AND embedding != ''")}
    finally:
        conn.close()
    specs |= {s for s in (choice.default_spec(), load_new_notebook_embedding(), load_rerank()) if s}
    prefix = f"{onnx_models.ONNX}:"
    return {s[len(prefix):] for s in specs if s.startswith(prefix)}


def drop_unused_onnx_models() -> int:
    """Một lần duy nhất (lên từ bản 1.9.10): xoá mô hình ONNX đã tự tải mà không ai dùng. Trả về số byte lấy lại.
    Thư mục mô hình do bên ngoài chỉ định (ONNX_MODELS_DIR - bộ kiểm thử, công cụ đo) thì không đụng tới."""
    from ..retrieval import onnx_models
    from . import addons

    if onnx_models.env_root() is not None or _onnx_marker().exists():
        return 0
    keep = _kept_onnx_models()
    busy = {a.onnx for a in addons.ADDONS if a.onnx and (addons._jobs.get(a.id) or {}).get("running")}
    freed = 0
    for m in onnx_models.MODELS:
        d = onnx_models.model_dir(m)
        if m.id in keep or m.id in busy or not d.exists():
            continue
        size = addons._dir_size(d)
        shutil.rmtree(d, ignore_errors=True)
        freed += size
        log.info("Đã xoá mô hình %s (bản 1.9.10 tự tải, không sổ tay nào dùng): %d MB", m.id, size // MB)
    for model_id in sorted(keep):
        if model_id in onnx_models.BY_ID and onnx_models.downloaded(onnx_models.BY_ID[model_id]):
            log.info("Giữ mô hình %s (đang được dùng): hiện là đã cài ở Cài đặt → Bộ cài", model_id)
    try:
        _onnx_marker().write_text(__version__, encoding="utf-8")
    except OSError:
        pass
    return freed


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
                if a.requirements and a.requirements not in done and addons._packages_ready(a):
                    done.add(a.requirements)
                    freed += addons._prune(a)
        for d in _stale_dirs():
            size = addons._dir_size(d) if d.is_dir() else 0
            shutil.rmtree(d, ignore_errors=True)
            freed += size
            log.info("Đã xoá thư mục không còn dùng: %s", d)
        # Cả bản chạy từ thư mục mã nguồn: bản 1.9.10 tự tải mô hình vào backend/.models.
        freed += drop_unused_onnx_models()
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


__all__ = ["compact_database", "drop_unused_onnx_models", "orphan_packages", "run_after_update", "start"]
