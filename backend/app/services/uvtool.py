"""uv - công cụ cài thư viện Python của bản cài npm - chỉ có mặt trên máy khi cần (~32 MB).

rsbook tải uv khi cài lần đầu hoặc khi thư viện lõi đổi sau cập nhật, rồi xoá khi xong. Trong lúc chạy, Cài đặt →
Bộ cài cần uv để cài thư viện: ensure() tải về ~/.researchbook/bin (kiểm tra SHA-256 như rsbook), release() xoá
ngay sau khi cài xong. uv có sẵn của máy (rsbook truyền qua RESEARCHBOOK_UV) không bao giờ bị xoá.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import platform
import sys
import tarfile
import threading
import zipfile
from pathlib import Path

from ..config import HOME_DIR
from ..i18n import tr

log = logging.getLogger("researchbook.uv")

BASE_URL = "https://github.com/astral-sh/uv/releases/latest/download"   # đổi được bằng RESEARCHBOOK_UV_URL (test)
MAX_ARCHIVE = 80 * 1024 * 1024
_lock = threading.Lock()


class UvError(RuntimeError):
    """Không tải được uv. Thông báo bọc tr() (trong luồng cài nền: câu tiếng Việt gốc, addons.status() dịch lại)."""


def _exe() -> str:
    return "uv.exe" if os.name == "nt" else "uv"


def own_path() -> Path | None:
    """Nơi rsbook / máy chủ đặt uv tự tải (chỉ bản cài npm có thư mục dữ liệu riêng)."""
    return HOME_DIR / "bin" / _exe() if HOME_DIR else None


def find() -> str | None:
    """uv dùng được ngay (không tải): uv rsbook truyền vào, hoặc bản tự tải còn trên máy."""
    env = (os.environ.get("RESEARCHBOOK_UV") or "").strip()
    if env and Path(env).is_file():
        return env
    own = own_path()
    return str(own) if own and own.is_file() else None


def _asset() -> tuple[str, str] | None:
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}.get(platform.machine().lower())
    if not arch:
        return None
    if sys.platform == "win32":
        return f"uv-{arch}-pc-windows-msvc", "zip"
    if sys.platform == "darwin":
        return f"uv-{arch}-apple-darwin", "tar.gz"
    if sys.platform.startswith("linux"):
        return f"uv-{arch}-unknown-linux-gnu", "tar.gz"
    return None


def _member(data: bytes, ext: str) -> bytes:
    """Chỉ đọc đúng tệp uv trong gói (không giải nén cả gói ra đĩa)."""
    exe = _exe()
    if ext == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                if not info.is_dir() and info.filename.replace("\\", "/").rsplit("/", 1)[-1] == exe:
                    return z.read(info)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            for m in t.getmembers():
                if m.isfile() and m.name.rsplit("/", 1)[-1] == exe:
                    f = t.extractfile(m)
                    if f is not None:
                        return f.read()
    raise UvError(tr("Tệp tải về không có uv."))


def ensure() -> str | None:
    """uv để cài thư viện. Bản cài npm chưa có thì tải về; None = không phải bản cài npm (dùng pip của máy)."""
    with _lock:
        found = find()
        if found or HOME_DIR is None:
            return found
        asset = _asset()
        if asset is None:
            raise UvError(tr("Chưa hỗ trợ cài thêm thư viện trên loại máy này."))
        import httpx

        name = f"{asset[0]}.{asset[1]}"
        base = (os.environ.get("RESEARCHBOOK_UV_URL") or BASE_URL).rstrip("/")
        log.warning("Tải công cụ cài đặt (uv)…")
        try:
            with httpx.Client(timeout=120, follow_redirects=True) as client:
                resp = client.get(f"{base}/{name}")
                resp.raise_for_status()
                data = resp.content
                sha = client.get(f"{base}/{name}.sha256")
                sha.raise_for_status()
        except httpx.HTTPError as exc:
            raise UvError(tr("Không tải được công cụ cài đặt. Kiểm tra kết nối mạng rồi thử lại.")) from exc
        if len(data) > MAX_ARCHIVE:
            raise UvError(tr("Tệp công cụ cài đặt tải về không hợp lệ."))
        want = (sha.text.strip().split() or [""])[0].lower()
        if hashlib.sha256(data).hexdigest() != want:
            raise UvError(tr("Tệp công cụ cài đặt tải về bị hỏng. Hãy thử lại."))
        dest = own_path()
        assert dest is not None
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(_member(data, asset[1]))
        if os.name != "nt":
            part.chmod(0o755)
        os.replace(part, dest)
        return str(dest)


def release() -> None:
    """Xoá uv tự tải khi xong việc (lần sau cần thì tải lại). uv có sẵn của máy nằm ngoài thư mục dữ liệu: giữ."""
    own = own_path()
    if own is None or os.environ.get("RESEARCHBOOK_KEEP_UV") == "1":
        return
    with _lock:
        try:
            own.unlink(missing_ok=True)
        except OSError:
            pass   # Windows: đang chạy dở ở tiến trình khác - để lần sau rsbook xoá
