"""Bộ cài thêm (Cài đặt → Bộ cài): các phần NẶNG, tuỳ chọn, để bản cài lõi của ResearchBook nhẹ.

- Bộ đọc hiểu chạy trên máy: onnxruntime + tokenizers + numpy (và thư viện phụ của chúng) + model
  multilingual-e5-small (~135 MB, tải từ Hugging Face, kiểm tra SHA-256).

Thêm mục mới: khai báo trong ADDONS (tệp requirements riêng trong backend/ + phần dữ liệu tải thêm trong
_data_dirs / _data_ready / _fetch_data).

Cài: chạy nền (uv nếu có - bản cài bằng npm truyền RESEARCHBOOK_UV - không thì pip) vào CHÍNH môi trường Python đang
chạy máy chủ, rồi tải phần dữ liệu (model). Cài đúng các thư viện ghi trong tệp requirements (--no-deps): thư viện phụ
mà chúng khai báo (vd. huggingface_hub của tokenizers, protobuf của onnxruntime) không dùng khi chạy, bỏ đi nhẹ hơn
~25 MB. Sau đó cắt thư mục test và công cụ cho người phát triển trong thư viện (_prune, ~14 MB). Giao diện hỏi tiến độ qua GET /api/addons.

Gỡ: xoá đúng các thư viện chỉ add-on đó cần (không đụng thư viện lõi hay của add-on khác đang cài) và phần dữ liệu đã
tải. Thư viện đang được nạp trong máy chủ (Windows khoá file .dll) thì hẹn gỡ ở lần khởi động sau
(process_pending() chạy đầu tiên lúc khởi động, trước khi có gì nạp chúng).
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, Callable

from ..config import BACKEND_DIR, settings

log = logging.getLogger("researchbook.addons")

MB = 1024 * 1024
INSTALL_TIMEOUT = 30 * 60   # giây: mạng chậm vẫn đủ


@dataclass(frozen=True)
class Addon:
    id: str
    title: str
    summary: str
    requirements: str               # tệp requirements trong backend/
    modules: tuple[str, ...]        # module cần có (kiểm tra đã cài - không import)
    download_mb: int                # ước tính dung lượng tải về
    disk_mb: int                    # ước tính dung lượng chiếm trên máy


# Dung lượng đo 12/2026 trên Windows 64-bit (Python 3.12): thư viện ~82 MB (sau khi cắt) + model ~130 MB.
ADDONS: tuple[Addon, ...] = (
    Addon("local-embed", "Bộ đọc hiểu chạy trên máy",
          "AI hiểu nghĩa câu hỏi ngay trên máy: miễn phí, không cần API key, tài liệu không rời khỏi máy. Chưa cài thì "
          "vẫn tìm theo từ khoá, hoặc chọn bộ đọc hiểu của một hãng AI.",
          "requirements-embed.txt", ("onnxruntime", "tokenizers", "numpy"), 160, 215),
)

# Phần không dùng khi chạy, cắt sau khi cài (đường dẫn trong site-packages). Thư mục tên "tests" của mọi thư viện
# của add-on cũng bị cắt. KHÔNG cắt numpy/testing (là API công khai của numpy).
PRUNE = ("onnxruntime/transformers", "onnxruntime/quantization", "onnxruntime/tools", "onnxruntime/datasets",
         "numpy/f2py", "numpy/_core/include", "numpy/doc")


def find(addon_id: str) -> Addon | None:
    return next((a for a in ADDONS if a.id == addon_id), None)


def _state_dir() -> Path:
    d = settings.data_dir / "addons"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ thư viện Python


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_names(path: Path) -> list[str]:
    names = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return names
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            m = re.match(r"[A-Za-z0-9._-]+", line)
            if m:
                names.append(_norm(m.group(0)))
    return names


def _requires(name: str) -> list[str]:
    try:
        reqs = metadata.distribution(name).requires or []
    except metadata.PackageNotFoundError:
        return []
    out = []
    for r in reqs:
        if "extra ==" in r:
            continue
        m = re.match(r"[A-Za-z0-9._-]+", r)
        if m:
            out.append(_norm(m.group(0)))
    return out


def _closure(roots: list[str]) -> set[str]:
    """Các thư viện ĐÃ CÀI mà roots cần (gồm cả roots)."""
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        try:
            metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        seen.add(name)
        stack.extend(_requires(name))
    return seen


def _installed_names() -> set[str]:
    return {_norm(d.metadata["Name"]) for d in metadata.distributions() if d.metadata["Name"]}


def _removable(addon: Addon) -> list[str]:
    """Thư viện gỡ được khi gỡ add-on: thuộc add-on này và KHÔNG thư viện nào khác đang cài cần tới (thư viện lõi,
    add-on khác, bộ công cụ kiểm thử...)."""
    mine = _closure(_requirement_names(BACKEND_DIR / addon.requirements))
    others = [n for n in _installed_names() if n not in mine]
    # requirements-dev.txt chỉ có ở thư mục mã nguồn (bộ kiểm thử dùng trực tiếp httpx2...), không có trong bản npm.
    keep = _closure(others + _requirement_names(BACKEND_DIR / "requirements.txt")
                    + _requirement_names(BACKEND_DIR / "requirements-dev.txt") + ["pip", "setuptools", "wheel"])
    return sorted(mine - keep)


def _dist_size(name: str) -> int:
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        return 0
    total = 0
    for f in dist.files or []:
        try:
            total += Path(dist.locate_file(f)).stat().st_size
        except OSError:
            pass
    return total


def _dir_size(path: Path) -> int:
    total = 0
    if path.is_dir():
        for p in path.rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    return total


def _packages_ready(addon: Addon) -> bool:
    importlib.invalidate_caches()
    return all(importlib.util.find_spec(m) is not None for m in addon.modules)


def _loaded(addon: Addon) -> bool:
    """Máy chủ đang nạp thư viện của add-on (Windows khoá file -> chưa gỡ được ngay)."""
    return any(m in sys.modules for m in addon.modules)


def _installer() -> list[str]:
    uv = (os.environ.get("RESEARCHBOOK_UV") or "").strip()
    if uv and Path(uv).is_file():
        return [uv, "pip"]
    return [sys.executable, "-m", "pip"]


def _pip(args: list[str]) -> None:
    cmd = _installer()
    if cmd[0] == sys.executable:
        full = cmd + args[:1] + ["--disable-pip-version-check"] + (["-y"] if args[0] == "uninstall" else []) + args[1:]
    else:
        full = cmd + args[:1] + ["--python", sys.executable] + args[1:]
    env = {**os.environ, "PYTHONUTF8": "1", "UV_LINK_MODE": "copy"}
    proc = subprocess.run(full, cwd=BACKEND_DIR, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=INSTALL_TIMEOUT, check=False)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        log.warning("Lệnh cài đặt lỗi (%s): %s", proc.returncode, " | ".join(tail))
        raise AddonError("Không cài được thư viện. Kiểm tra kết nối mạng rồi thử lại.")


class AddonError(RuntimeError):
    """Lỗi hiện cho người dùng (tiếng Việt)."""


# ------------------------------------------------------------------ phần dữ liệu tải thêm


def _data_dirs(addon: Addon) -> list[Path]:
    if addon.id == "local-embed":
        from ..retrieval import local_embed

        return [local_embed.model_dir()]
    return []


def _data_ready(addon: Addon) -> bool:
    if addon.id == "local-embed":
        from ..retrieval import local_embed

        return local_embed.model_ready()
    return True


def _fetch_data(addon: Addon, report: Callable[[str, float | None], None]) -> None:
    if addon.id == "local-embed":
        from ..retrieval import local_embed

        local_embed._packages = None   # vừa cài thư viện: kiểm tra lại
        local_embed._set(failed_at=0.0)
        done = threading.Event()

        def watch() -> None:
            while not done.wait(0.5):
                st = local_embed.state()
                got = int(st.get("downloaded") or 0)
                report(f"Đang tải mô hình ({got // MB}/{local_embed.DOWNLOAD_SIZE // MB} MB)",
                       min(1.0, got / local_embed.DOWNLOAD_SIZE))

        threading.Thread(target=watch, daemon=True).start()
        try:
            ok = local_embed.ensure_model()
        finally:
            done.set()
        if not ok:
            raise AddonError("Chưa tải được mô hình. Kiểm tra kết nối mạng rồi thử lại.")


# ------------------------------------------------------------------ trạng thái + cài / gỡ

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}   # add-on -> {"action", "step", "progress", "error"}


def _pending_file() -> Path:
    return _state_dir() / "pending.json"


def _pending() -> list[str]:
    try:
        data = json.loads(_pending_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in data.get("remove", []) if isinstance(x, str)] if isinstance(data, dict) else []


def _set_pending(ids: list[str]) -> None:
    path = _pending_file()
    if ids:
        path.write_text(json.dumps({"remove": sorted(set(ids))}), encoding="utf-8")
    elif path.exists():
        path.unlink()


def installed(addon: Addon) -> bool:
    return _packages_ready(addon) and _data_ready(addon)


def status(addon: Addon) -> dict[str, Any]:
    job = _jobs.get(addon.id)
    is_installed = installed(addon)
    size = 0
    if is_installed:
        size = sum(_dist_size(n) for n in _closure(_requirement_names(BACKEND_DIR / addon.requirements)))
        size += sum(_dir_size(d) for d in _data_dirs(addon))
    return {
        "id": addon.id,
        "title": addon.title,
        "summary": addon.summary,
        "download_mb": addon.download_mb,
        "disk_mb": addon.disk_mb,
        "installed": is_installed,
        "size_mb": round(size / MB) if size else None,
        "pending_removal": addon.id in _pending(),
        "busy": job["action"] if job and job.get("running") else None,
        "step": job.get("step") if job else None,
        "progress": job.get("progress") if job else None,
        "error": job.get("error") if job else None,
    }


def all_status() -> list[dict[str, Any]]:
    return [status(a) for a in ADDONS]


def _run_job(addon: Addon, action: str, work: Callable[[Callable[[str, float | None], None]], None]) -> None:
    def report(step: str, progress: float | None) -> None:
        with _lock:
            _jobs[addon.id].update(step=step, progress=progress)

    try:
        work(report)
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None, "error": None}
    except AddonError as exc:
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None,
                               "error": str(exc)}
    except Exception:  # noqa: BLE001
        log.exception("Lỗi khi %s %s", action, addon.id)
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None,
                               "error": "Có lỗi khi cài đặt. Hãy thử lại."}


def _start(addon: Addon, action: str, work: Callable[[Callable[[str, float | None], None]], None]) -> None:
    with _lock:
        if any(j.get("running") for j in _jobs.values()):
            raise AddonError("Đang cài / gỡ một mục khác, hãy đợi xong.")
        _jobs[addon.id] = {"action": action, "running": True, "step": "Đang chuẩn bị", "progress": None,
                           "error": None}
    threading.Thread(target=_run_job, args=(addon, action, work), daemon=True, name=f"addon-{addon.id}").start()


def install(addon_id: str) -> None:
    addon = find(addon_id)
    if addon is None:
        raise AddonError("Không có mục này.")
    pending = _pending()
    if addon.id in pending:  # đổi ý: bỏ hẹn gỡ
        _set_pending([x for x in pending if x != addon.id])
        if installed(addon):
            return

    def work(report: Callable[[str, float | None], None]) -> None:
        if not _packages_ready(addon):
            report("Đang tải và cài thư viện", None)
            _pip(["install", "--no-deps", "-r", str(BACKEND_DIR / addon.requirements)])
            importlib.invalidate_caches()
            _prune(addon)
            if not _packages_ready(addon):
                raise AddonError("Đã cài nhưng chưa dùng được. Hãy khởi động lại ResearchBook rồi thử lại.")
        if not _data_ready(addon):
            _fetch_data(addon, report)
        _after_change(addon)

    _start(addon, "install", work)


def uninstall(addon_id: str) -> str:
    """Gỡ ngay nếu được; thư viện đang được dùng thì hẹn gỡ ở lần khởi động sau. Trả về thông báo."""
    addon = find(addon_id)
    if addon is None:
        raise AddonError("Không có mục này.")
    if _loaded(addon):
        _set_pending(_pending() + [addon.id])
        return f"{addon.title} đang được dùng: sẽ gỡ khi ResearchBook khởi động lại."

    def work(report: Callable[[str, float | None], None]) -> None:
        report("Đang gỡ", None)
        _remove(addon)
        _after_change(addon)

    _start(addon, "uninstall", work)
    return f"Đang gỡ {addon.title}."


def _remove(addon: Addon) -> None:
    names = _removable(addon)
    if names:
        _pip(["uninstall", *names])
    for d in _data_dirs(addon):
        shutil.rmtree(d, ignore_errors=True)
    importlib.invalidate_caches()


def _site_packages() -> Path:
    import sysconfig

    return Path(sysconfig.get_paths()["purelib"])


def _prune(addon: Addon) -> int:
    """Cắt thư mục test / công cụ cho người phát triển của các thư viện add-on (không dùng khi chạy). Trả về số byte."""
    sp = _site_packages()
    freed = 0
    targets = [sp / x for x in PRUNE]
    for mod in addon.modules:
        root = sp / mod
        if root.is_dir():
            targets += [d for d in root.rglob("tests") if d.is_dir()]
    for d in targets:
        if d.is_dir():
            freed += _dir_size(d)
            shutil.rmtree(d, ignore_errors=True)
    return freed


def _after_change(addon: Addon) -> None:
    if addon.id == "local-embed":
        from ..retrieval import local_embed

        local_embed._packages = None
        from ..retrieval.embedding import embed_in_background

        embed_in_background()   # sổ tay đang dùng bộ chạy trên máy đọc tiếp ngay


def process_pending() -> None:
    """Chạy lúc máy chủ khởi động (trước khi có gì nạp thư viện của add-on): gỡ các mục đã hẹn."""
    ids = _pending()
    if not ids:
        return
    left = []
    for addon_id in ids:
        addon = find(addon_id)
        if addon is None:
            continue
        if _loaded(addon):
            left.append(addon_id)
            continue
        try:
            _remove(addon)
            log.info("Đã gỡ %s (hẹn từ lần trước)", addon.title)
        except AddonError as exc:
            log.warning("Chưa gỡ được %s: %s", addon.title, exc)
            left.append(addon_id)
    _set_pending(left)


__all__ = ["ADDONS", "Addon", "AddonError", "all_status", "find", "install", "installed", "process_pending",
           "status", "uninstall"]
