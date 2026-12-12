"""API key của các nhà cung cấp: đọc / ghi backend/.env từ trang Cài đặt (không cần sửa tay).

- Chỉ ghi đúng dòng KEY=... của biến được đổi; mọi dòng khác (chú thích, cấu hình) giữ nguyên.
  Biến chưa có trong .env thì thêm vào cuối file.
- Ghi an toàn: viết ra file tạm rồi thay thế (os.replace), không để .env dở dang nếu máy tắt.
- Key KHÔNG BAO GIỜ được trả về trình duyệt: API chỉ cho biết đã có key chưa và 4 ký tự cuối.
- Biến đặt bằng biến môi trường của Windows được ưu tiên hơn .env (giống python-dotenv) ->
  trang Cài đặt báo "đặt từ hệ thống" và không cho sửa.
"""

from __future__ import annotations

import os
import re
import tempfile
import threading
from pathlib import Path

from ..config import ENV_FILE, SYSTEM_ENV_NAMES

_lock = threading.Lock()
_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
# Key chỉ gồm ký tự in được, không khoảng trắng / dấu ngoặc / xuống dòng (chống chèn dòng vào .env).
_KEY_OK = re.compile(r"^[\x21-\x7e]{8,512}$")
_FORBIDDEN = set("\"'`#\\=$ ")


class KeyError_(ValueError):
    """Key không hợp lệ (thông báo tiếng Việt)."""


def env_path() -> Path:
    return ENV_FILE


def is_system(name: str) -> bool:
    """Biến được đặt bằng biến môi trường của hệ thống (ưu tiên hơn .env)."""
    return name in SYSTEM_ENV_NAMES


def current(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def hint(value: str) -> str | None:
    """Gợi ý nhận diện key mà không lộ key: 4 ký tự cuối."""
    value = value.strip()
    return f"…{value[-4:]}" if len(value) >= 8 else None


def validate(value: str) -> str:
    value = value.strip()
    if not value:
        raise KeyError_("Key đang để trống.")
    if not _KEY_OK.match(value) or any(c in _FORBIDDEN for c in value):
        raise KeyError_("Key có ký tự không hợp lệ (dấu cách, dấu ngoặc, xuống dòng...). Hãy dán lại đúng key.")
    return value


def _read_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8-sig").splitlines()


def write(name: str, value: str | None) -> None:
    """Đặt (value) hoặc xoá (None/"") một biến trong .env, rồi cập nhật os.environ."""
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,63}", name):
        raise KeyError_("Tên biến không hợp lệ.")
    if is_system(name):
        raise KeyError_(f"{name} đang được đặt bằng biến môi trường của Windows nên không sửa ở đây được. "
                        "Hãy xoá biến đó trong Windows (System Properties → Environment Variables) trước.")
    value = (value or "").strip()
    if value:
        value = validate(value)
    path = env_path()
    with _lock:
        lines = _read_lines(path)
        new_line = f"{name}={value}"
        found = False
        out: list[str] = []
        for line in lines:
            m = _LINE.match(line)
            if m and m.group(1) == name:
                if not found:
                    out.append(new_line)
                    found = True
                continue  # bỏ dòng trùng tên phía sau (nếu có)
            out.append(line)
        if not found:
            if out and out[-1].strip():
                out.append("")
            out.append(new_line)
        text = "\n".join(out) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".env.", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        if value:
            os.environ[name] = value
        else:
            os.environ.pop(name, None)


__all__ = ["KeyError_", "current", "env_path", "hint", "is_system", "validate", "write"]
