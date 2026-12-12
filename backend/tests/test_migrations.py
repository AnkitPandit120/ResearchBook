"""Migration 008 dựng lại bảng sources: dữ liệu cũ (nguồn, đoạn, chỉ mục FTS, chat, ghi chú)
phải còn nguyên, khoá ngoại và xoá dây chuyền vẫn hoạt động."""

from __future__ import annotations

import sqlite3

from app.db import connect, migrate


def _seed_v7(path) -> None:
    assert migrate(path, target=7) == 7
    c = connect(path)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute(
            "INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
            " page_count, token_estimate) VALUES ('s1', 'nb', 'pdf', 'Sách', 'ready', 1, 't', 't', 3, 50)"
        )
        c.execute("INSERT INTO source_contents (source_id, text) VALUES ('s1', 'Ngô Quyền đánh tan quân Nam Hán')")
        c.execute(
            "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
            " VALUES ('s1', 'nb', 0, 'Ngô Quyền đánh tan quân Nam Hán', 'ngo quyen danh tan quan nam han', 0, 31)"
        )
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at) VALUES ('m1', 'nb', 'user', 'hỏi', 't')")
        c.execute("INSERT INTO notes (id, notebook_id, title, content, created_at, updated_at)"
                  " VALUES ('n1', 'nb', 'Ghi chú', 'x', 't', 't')")
    c.close()


def test_migration_008_keeps_data_and_foreign_keys(tmp_path):
    db = tmp_path / "old.db"
    _seed_v7(db)
    assert migrate(db) >= 8
    c = connect(db)
    try:
        assert c.execute("SELECT title, page_count, ocr_model FROM sources").fetchone()[:] == ("Sách", 3, None)
        assert c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM source_contents").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 1
        # Chỉ mục tìm kiếm (FTS5) vẫn dùng được.
        assert c.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'quyen'").fetchall()
        assert c.execute("SELECT rowid FROM chunks_fts_exact WHERE chunks_fts_exact MATCH 'Quyền'").fetchall()
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        # Loại nguồn mới được chấp nhận; loại lạ vẫn bị chặn.
        with c:
            c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                      " VALUES ('s2', 'nb', 'image', 'Ảnh', 't', 't')")
        try:
            with c:
                c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                          " VALUES ('s3', 'nb', 'exe', 'x', 't', 't')")
            raise AssertionError("CHECK type phải chặn loại lạ")
        except sqlite3.IntegrityError:
            pass
        # Xoá nguồn -> xoá dây chuyền đoạn và nội dung (khoá ngoại trỏ đúng bảng mới).
        with c:
            c.execute("DELETE FROM sources WHERE id = 's1'")
        assert c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM source_contents").fetchone()[0] == 0
        # Xoá notebook -> xoá nguồn còn lại.
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        assert c.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    finally:
        c.close()


def test_migrate_is_idempotent(tmp_path):
    db = tmp_path / "x.db"
    v = migrate(db)
    assert migrate(db) == v
