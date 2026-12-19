"""Kết nối SQLite và chạy migration.

- Mỗi request mở một kết nối riêng (SQLite mở rất nhanh, tránh lỗi đa luồng).
- Migration là các file NNN_*.sql trong app/migrations, phiên bản hiện tại lưu
  ở PRAGMA user_version. Mỗi file chạy trong một transaction.
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from .config import settings

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_MIGRATION_RE = re.compile(r"^(\d{3})_[\w-]+\.sql$")
FK_OFF_MARK = "-- researchbook: foreign_keys=off"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id() -> str:
    return uuid.uuid4().hex


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def _migration_files() -> list[tuple[int, Path]]:
    files = []
    for p in MIGRATIONS_DIR.iterdir():
        m = _MIGRATION_RE.match(p.name)
        if m:
            files.append((int(m.group(1)), p))
    files.sort()
    return files


def migrate(db_path: Path | None = None, target: int | None = None) -> int:
    """Áp dụng các migration chưa chạy (tới phiên bản target, mặc định: mới nhất).
    Trả về phiên bản schema sau cùng."""
    conn = connect(db_path)
    try:
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        for version, path in _migration_files():
            if version <= current or (target is not None and version > target):
                continue
            sql = path.read_text(encoding="utf-8")
            # Migration dựng lại bảng (vd. đổi CHECK) phải chạy với khoá ngoại TẮT, nếu không
            # DROP TABLE sẽ xoá dây chuyền dữ liệu ở bảng con. PRAGMA này không có tác dụng
            # trong transaction nên đặt trước BEGIN; sau đó kiểm tra lại toàn vẹn khoá ngoại.
            fk_off = sql.lstrip().startswith(FK_OFF_MARK)
            if fk_off:
                conn.execute("PRAGMA foreign_keys = OFF")
            # executescript tự COMMIT trước khi chạy, nên tự bọc BEGIN/COMMIT.
            try:
                conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {version};")
                if fk_off:
                    broken = conn.execute("PRAGMA foreign_key_check").fetchall()
                    if broken:
                        raise RuntimeError(f"vi phạm khoá ngoại sau migration: {broken[:5]}")  # i18n-ignore: lỗi khởi động, chỉ vào log
                conn.execute("COMMIT")
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise RuntimeError(f"Migration {path.name} thất bại: {exc}") from exc  # i18n-ignore: lỗi khởi động, chỉ vào log
            finally:
                if fk_off:
                    conn.execute("PRAGMA foreign_keys = ON")
            current = version
        return current
    finally:
        conn.close()


def get_db() -> Iterator[sqlite3.Connection]:
    """Dependency cho FastAPI: một kết nối cho mỗi request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
