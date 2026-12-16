"""Tự sao lưu database trước khi bản mới chạy lần đầu trên dữ liệu cũ (services/backup.before_update)."""

from __future__ import annotations

import os
import sqlite3
import time
import zipfile
from types import SimpleNamespace

import pytest

from app import __version__
from app.services import backup


@pytest.fixture()
def data(tmp_path, monkeypatch):
    fake = SimpleNamespace(data_dir=tmp_path, db_path=tmp_path / "researchbook.db", uploads_dir=tmp_path / "uploads")
    monkeypatch.setattr(backup, "settings", fake)
    return fake


def make_db(path, rows=3):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    conn.executemany("INSERT INTO notes (body) VALUES (?)", [(f"ghi chú {i}",) for i in range(rows)])
    conn.commit()
    conn.close()


def autos(data):
    return sorted((data.data_dir / "backups").glob("researchbook-auto-*.zip"))


def test_fresh_install_does_not_back_up(data):
    assert backup.before_update() is None              # chưa có database
    backup.mark_version()
    assert (data.data_dir / backup.VERSION_MARK).read_text(encoding="utf-8") == __version__


def test_backs_up_database_once_when_version_changes(data):
    make_db(data.db_path)
    (data.data_dir / backup.VERSION_MARK).write_text("0.9.1", encoding="utf-8")
    out = backup.before_update()
    assert out is not None and out.name.endswith(f"-to-v{__version__}.zip")
    with zipfile.ZipFile(out) as z:
        assert set(z.namelist()) == {"researchbook.db", "README.txt"}   # chỉ database, không chép uploads
        assert "0.9.1" in z.read("README.txt").decode()
        z.extract("researchbook.db", data.data_dir / "x")
    conn = sqlite3.connect(data.data_dir / "x" / "researchbook.db")
    assert conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 3
    conn.close()
    # Khởi động lại khi migration lỗi giữa chừng (chưa ghi dấu phiên bản): không chụp đè bản sạch.
    assert backup.before_update() is None and len(autos(data)) == 1
    backup.mark_version()
    assert backup.before_update() is None              # đã chạy bản này rồi
    listed = backup.list_backups()
    assert listed[0]["auto"] and listed[0]["to_version"] == __version__
    assert backup.backup_path(out.name) == out
    assert not list((data.data_dir / "backups").glob(".snapshot*")) and not list((data.data_dir / "backups").glob("*.part"))


def test_old_install_without_mark_is_backed_up(data):
    make_db(data.db_path)                               # bản cũ (≤ 1.8.6) chưa ghi dấu phiên bản
    assert backup.before_update() is not None


def test_keeps_last_three_auto_and_ten_manual(data):
    d = backup.backups_dir()
    for i in range(5):
        for name in (f"researchbook-auto-2026-01-0{i + 1}_000000-to-v1.{i}.zip", f"researchbook-backup-2026-01-0{i + 1}_000000.zip"):
            (d / name).write_bytes(b"x")
            t = time.time() - 1000 + i
            os.utime(d / name, (t, t))
    backup._prune()
    assert [p.name for p in autos(data)] == [f"researchbook-auto-2026-01-0{i}_000000-to-v1.{i - 1}.zip" for i in (3, 4, 5)]
    assert len(list(d.glob("researchbook-backup-*.zip"))) == 5   # bản bấm tay không bị bản tự động đẩy ra


@pytest.mark.parametrize("name", ["researchbook-auto-2026-01-01_000000-to-v1.8.zip/../x", "..\\researchbook.db",
                                  "researchbook-auto-x.zip", "researchbook-auto-2026-01-01_000000-to-vabc.zip"])
def test_rejects_unknown_names(data, name):
    assert backup.backup_path(name) is None
