"""Tệp báo lỗi (Cài đặt → Giới thiệu → "Tạo tệp báo lỗi"): một tệp .txt gom phiên bản, cấu hình, tình trạng các phần
và nhật ký gần đây để bạn bè gửi cho người phát triển khi gặp sự cố.

Riêng tư: KHÔNG lấy nội dung tài liệu, câu hỏi, câu trả lời, ghi chú hay tên notebook / nguồn - chỉ số đếm, mã lỗi và
nhật ký. Trước khi trả về, redact() xoá mọi API key / token / mật khẩu (giá trị thật đang dùng + các mẫu key quen thuộc),
địa chỉ email, và thay thư mục người dùng (có tên tài khoản Windows) bằng "~".

Nhật ký: RecentLogs giữ ~3.000 dòng gần nhất trong bộ nhớ (mọi cách chạy: rsbook, start.bat, uvicorn tự chạy), cộng
đuôi tệp nhật ký của rsbook (~/.researchbook/logs) nếu có.
"""

# i18n-ignore-file: tệp báo lỗi tải về để gửi cho người phát triển (đọc tiếng Việt), không hiện trên giao diện.

from __future__ import annotations

import collections
import dataclasses
import json
import logging
import os
import platform
import re
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .. import __version__
from ..config import HOME_DIR, settings

MAX_LOG_LINES = 3_000
FILE_TAIL_LINES = 600
REDACTED = "[đã xoá]"

# ------------------------------------------------------------------ nhật ký gần đây (trong bộ nhớ)


def _keep(record: logging.LogRecord) -> bool:
    """Bỏ dòng không giúp chẩn đoán: nhật ký truy cập thành công kiểu GET (giao diện hỏi đều đặn), và lỗi rác của
    asyncio trên Windows khi trình duyệt / điện thoại tự đóng kết nối (ConnectionResetError 10054)."""
    if record.name == "uvicorn.access":
        args = record.args if isinstance(record.args, tuple) else ()
        method = str(args[1]) if len(args) > 1 else ""
        status = args[4] if len(args) > 4 else 0
        return method not in ("GET", "HEAD") or (isinstance(status, int) and status >= 400)
    if record.name == "asyncio" and record.exc_info and isinstance(record.exc_info[1], ConnectionResetError):
        return False
    return True


_TICKET_PARAM = re.compile(r"(?i)([?&](?:unlock|ticket|dl)=)[^\s&\"'#]+")


def _scrub_access(record: logging.LogRecord) -> bool:
    args = record.args
    if isinstance(args, tuple) and len(args) > 2 and isinstance(args[2], str) and "=" in args[2]:
        record.args = (*args[:2], _TICKET_PARAM.sub(r"\1" + REDACTED, args[2]), *args[3:])
    return True


class RecentLogs(logging.Handler):
    def __init__(self, capacity: int = MAX_LOG_LINES) -> None:
        super().__init__(level=logging.INFO)
        self.addFilter(_keep)
        self.lines: collections.deque[str] = collections.deque(maxlen=capacity)
        self._guard = threading.Lock()
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line = self.format(record)
        except Exception:  # noqa: BLE001 - nhật ký hỏng không được làm hỏng app
            return
        with self._guard:
            self.lines.append(line)

    def snapshot(self) -> list[str]:
        with self._guard:
            return list(self.lines)


_buffer: RecentLogs | None = None


def install_log_buffer() -> RecentLogs:
    """Gắn bộ đệm vào logger gốc và logger của uvicorn (một lần)."""
    global _buffer
    if _buffer is None:
        _buffer = RecentLogs()
        # "uvicorn.error" chuyển tiếp lên "uvicorn" (gắn cả hai thì mỗi dòng bị chép đôi); "uvicorn.access" không
        # chuyển tiếp nên gắn riêng (giữ các yêu cầu ghi dữ liệu và yêu cầu lỗi - xem _keep).
        for name in ("", "uvicorn", "uvicorn.access"):
            logging.getLogger(name).addHandler(_buffer)
        logging.getLogger("uvicorn.access").addFilter(_scrub_access)
        if logging.getLogger().level > logging.INFO or logging.getLogger().level == logging.NOTSET:
            logging.getLogger("researchbook").setLevel(logging.INFO)
    return _buffer


# ------------------------------------------------------------------ xoá thông tin nhạy cảm

_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASS)$", re.IGNORECASE)
# (mẫu, giữ nhóm 1): mẫu "tên=giá trị" giữ phần tên, chỉ xoá giá trị.
_PATTERNS: list[tuple[re.Pattern[str], bool]] = [
    (re.compile(r"\bsk-(?:ant-|proj-|or-v1-)?[A-Za-z0-9_\-]{16,}"), False),     # OpenAI, Anthropic, OpenRouter
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), False),                            # Google
    (re.compile(r"\b(?:xai|gsk|pa|jina|hf|ghp|gho|github_pat|nvapi)[_-][A-Za-z0-9_\-]{20,}"), False),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}"), False),
    (_TICKET_PARAM, True),
    (re.compile(r"(?i)((?:api[_-]?key|x-api-key|token|password|passwd|secret|authorization|cookie|session)"
                r"[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&]{6,}"), True),
]
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")


def _secret_values() -> list[str]:
    """Giá trị thật của các biến bí mật (môi trường + tệp .env đang dùng) để xoá đúng chúng dù có dạng lạ."""
    values: set[str] = set()
    for k, v in os.environ.items():
        if _SECRET_NAME.search(k) and v and len(v.strip()) >= 6:
            values.add(v.strip())
    try:
        for line in settings_env_file().read_text(encoding="utf-8", errors="replace").splitlines():
            k, sep, v = line.partition("=")
            v = v.strip().strip("\"'")
            if sep and _SECRET_NAME.search(k.strip()) and len(v) >= 6:
                values.add(v)
    except OSError:
        pass
    return sorted(values, key=len, reverse=True)


def settings_env_file() -> Path:
    from ..config import ENV_FILE

    return Path(ENV_FILE)


def redact(text: str, secrets: list[str] | None = None) -> str:
    for value in secrets if secrets is not None else _secret_values():
        text = text.replace(value, REDACTED)
    for pat, keep_name in _PATTERNS:
        text = pat.sub((lambda m: m.group(1) + REDACTED) if keep_name else REDACTED, text)
    text = _EMAIL.sub("[email]", text)
    home = str(Path.home())
    if len(home) > 3:
        for variant in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
            text = re.sub(re.escape(variant), "~", text, flags=re.IGNORECASE)
    return text


# ------------------------------------------------------------------ nội dung tệp


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for p in path.rglob("*") if path.is_dir() else []:
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def _mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def _section(title: str, lines: list[str]) -> list[str]:
    return ["", f"== {title} ==", *lines]


def _safe(fn, *args) -> list[str]:  # type: ignore[no-untyped-def]
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - một phần lỗi vẫn tạo được phần còn lại
        return [f"(không lấy được: {type(exc).__name__}: {exc})"]


def _versions() -> list[str]:
    from . import system

    st = system.status()
    return [
        f"ResearchBook {__version__} · cách chạy: {st['mode']} · bản mới trên npm: {st.get('latest_version') or '-'}",
        f"Hệ điều hành: {platform.platform()} ({platform.machine()})",
        f"Python {platform.python_version()} ({sys.executable})",
        f"Node: {os.environ.get('RESEARCHBOOK_NODE_VERSION') or '-'} · rsbook: {os.environ.get('RESEARCHBOOK_CLI_VERSION') or '-'}",
        f"Thư mục dữ liệu: {settings.data_dir}",
        f"Thời gian chạy: {int(time.time() - system.STARTED_AT)} giây · múi giờ: {time.strftime('%z')}",
    ]


def _config() -> list[str]:
    out = []
    for f in dataclasses.fields(settings):
        if _SECRET_NAME.search(f.name):
            continue
        value = getattr(settings, f.name)
        out.append(f"{f.name} = {value}")
    return out


def _providers() -> list[str]:
    from ..providers.registry import get_registry

    reg = get_registry()
    out = []
    for pid, p in reg.providers.items():
        picked = [m.model for m in reg.picked(pid)] if p.available else []
        out.append(f"{pid}: {'có key' if p.available else 'chưa có key'}"
                   f"{'' if reg.is_enabled(pid) else ' (đang tắt)'}{' · ' + ', '.join(picked) if picked else ''}")
    out += [f"lỗi models.json: {e}" for e in reg.errors]
    return out


def _addons() -> list[str]:
    from . import addons

    return [f"{a['id']}: {'đã cài' if a['installed'] else 'chưa cài'}"
            f"{' · ' + str(a['size_mb']) + ' MB' if a.get('size_mb') else ''}"
            f"{' · đang ' + a['busy'] if a.get('busy') else ''}{' · lỗi: ' + a['error'] if a.get('error') else ''}"
            for a in addons.all_status()]


def _data(conn: sqlite3.Connection) -> list[str]:
    q = lambda sql, *a: conn.execute(sql, a).fetchall()  # noqa: E731
    schema = q("PRAGMA user_version")[0][0]
    out = [f"schema: {schema} · database {_mb(_size(settings.db_path))} · uploads {_mb(_size(settings.uploads_dir))}",
           f"notebook: {q('SELECT COUNT(*) FROM notebooks')[0][0]}",
           "nguồn: " + ", ".join(f"{s} {n}" for s, n in q("SELECT status, COUNT(*) FROM sources GROUP BY status")),
           "nguồn theo loại: " + ", ".join(f"{t} {n}" for t, n in q("SELECT type, COUNT(*) FROM sources GROUP BY type")),
           f"đoạn: {q('SELECT COUNT(*) FROM chunks')[0][0]}",
           "vector: " + (", ".join(f"{m} {n}" for m, n in q("SELECT model, COUNT(*) FROM chunk_vectors GROUP BY model"))
                         or "-"),
           "tin nhắn: " + ", ".join(f"{s} {n}" for s, n in q("SELECT status, COUNT(*) FROM messages GROUP BY status"))]
    backups = settings.data_dir / "backups"
    out.append(f"bản sao lưu: {len(list(backups.glob('*.zip'))) if backups.is_dir() else 0}")
    return out


def _errors(conn: sqlite3.Connection) -> list[str]:
    out = ["Nguồn lỗi gần đây (loại · thời gian · lỗi):"]
    for t, at, err in conn.execute("SELECT type, updated_at, error FROM sources WHERE status = 'error'"
                                   " ORDER BY updated_at DESC LIMIT 15"):
        out.append(f"  {t} · {at} · {(err or '')[:300]}")
    out.append("Chat lỗi gần đây (model · thời gian · mã · thông báo):")
    for model, at, usage in conn.execute("SELECT model_id, created_at, usage FROM messages WHERE status = 'error'"
                                         " ORDER BY created_at DESC LIMIT 15"):
        try:
            u = json.loads(usage or "{}")
        except ValueError:
            u = {}
        out.append(f"  {model} · {at} · {u.get('error') or '-'} · {(u.get('error_message') or '')[:300]}")
    return out


def _logs() -> list[str]:
    lines = list(_buffer.snapshot()) if _buffer is not None else ["(chưa bật bộ đệm nhật ký)"]
    file = (HOME_DIR / "logs" / "researchbook.log") if HOME_DIR else None
    if file and file.is_file():
        try:
            tail = file.read_text(encoding="utf-8", errors="replace").splitlines()[-FILE_TAIL_LINES:]
            lines += ["", f"--- đuôi {file.name} ---", *tail]
        except OSError:
            pass
    return lines


def build(conn: sqlite3.Connection) -> str:
    lines = [f"ResearchBook - tệp báo lỗi · tạo lúc {time.strftime('%Y-%m-%d %H:%M:%S')}",
             "Tệp này KHÔNG chứa nội dung tài liệu, câu hỏi, câu trả lời hay API key. Mở xem trước khi gửi nếu muốn."]
    lines += _section("Phiên bản", _safe(_versions))
    lines += _section("Cấu hình", _safe(_config))
    lines += _section("Hãng AI", _safe(_providers))
    lines += _section("Bộ cài", _safe(_addons))
    lines += _section("Dữ liệu", _safe(_data, conn))
    lines += _section("Lỗi gần đây", _safe(_errors, conn))
    lines += _section("Nhật ký gần đây", _safe(_logs))
    return redact("\n".join(str(x) for x in lines) + "\n")


def filename() -> str:
    return f"researchbook-bao-loi-{time.strftime('%Y-%m-%d_%H%M%S')}.txt"


__all__ = ["RecentLogs", "build", "filename", "install_log_buffer", "redact"]
