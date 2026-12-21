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


def test_migration_024_answer_lang_zh_es_keeps_notebooks(tmp_path):
    """024 dựng lại bảng notebooks (CHECK answer_lang thêm zh / es): giữ mọi cột, dữ liệu con, khoá ngoại."""
    db = tmp_path / "v23.db"
    assert migrate(db, target=23) == 23
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at, chat_style, chat_length, password_hash,"
                  " embedding, pinned_at, answer_lang, title_locked) VALUES ('nb', 'Sổ', 't1', 't2', 'custom',"
                  " 'adaptive', 'h', 'local:e5', 'p', 'fr', 1)")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
                  " doc_lang) VALUES ('s1', 'nb', 'text', 'A', 'ready', 1, 't', 't', '')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
                  " doc_lang) VALUES ('s2', 'nb', 'text', 'B', 'ready', 1, 't', 't', 'vi')")
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at) VALUES ('m1', 'nb', 'user', 'x', 't')")
        c.execute("INSERT INTO notes (id, notebook_id, title, content, created_at, updated_at)"
                  " VALUES ('n1', 'nb', 'N', 'x', 't', 't')")
    cols_before = [r[1] for r in c.execute("PRAGMA table_info(notebooks)")]
    c.close()

    assert migrate(db, target=24) == 24
    c = connect(db)
    try:
        assert [r[1] for r in c.execute("PRAGMA table_info(notebooks)")] == cols_before
        row = c.execute("SELECT title, chat_style, chat_length, password_hash, embedding, pinned_at, answer_lang,"
                        " title_locked, created_at, updated_at FROM notebooks").fetchone()
        assert tuple(row) == ("Sổ", "custom", "adaptive", "h", "local:e5", "p", "fr", 1, "t1", "t2")
        # Nguồn trước đây "ngôn ngữ khác" ('') được đoán lại (NULL = tính bù); nguồn đã rõ giữ nguyên.
        assert dict(c.execute("SELECT id, doc_lang FROM sources").fetchall()) == {"s1": None, "s2": "vi"}
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with c:
            c.execute("UPDATE notebooks SET answer_lang = 'zh'")
            c.execute("UPDATE notebooks SET answer_lang = 'es'")
        for bad in ("pt", "de"):
            try:
                with c:
                    c.execute("UPDATE notebooks SET answer_lang = ?", (bad,))
                raise AssertionError("CHECK answer_lang phải chặn ngôn ngữ lạ")
            except sqlite3.IntegrityError:
                pass
        # Mặc định khi tạo mới vẫn là 'auto'; xoá notebook vẫn xoá dây chuyền.
        with c:
            c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb2', 'M', 't', 't')")
        assert c.execute("SELECT answer_lang FROM notebooks WHERE id = 'nb2'").fetchone()[0] == "auto"
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        for table in ("sources", "messages", "notes"):
            assert c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
    finally:
        c.close()


def test_migrations_028_029_keep_usage_and_sources(tmp_path):
    db = tmp_path / "v27.db"
    assert migrate(db, target=27) == 27
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'Sổ', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
                  " ocr_model, lang_note, doc_lang) VALUES ('s1', 'nb', 'image', 'Ảnh', 'ready', 0, 't', 't',"
                  " 'gemini:x', 'note', 'vi')")
        c.execute("INSERT INTO source_contents (source_id, text) VALUES ('s1', 'nội dung')")
        c.execute("INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end,"
                  " token_estimate) VALUES ('s1', 'nb', 0, 'nội dung', 'noi dung', 0, 8, 2)")
        c.execute("INSERT INTO usage_log (created_at, day, notebook_id, kind, model_id, provider, input_tokens,"
                  " output_tokens, cost_usd) VALUES ('t', '2026-12-01', 'nb', 'ocr', 'm', 'gemini', 10, 5, 0.01)")
    c.close()

    assert migrate(db) >= 29
    c = connect(db)
    try:
        src = c.execute("SELECT type, enabled, ocr_model, lang_note, doc_lang FROM sources WHERE id = 's1'").fetchone()
        assert tuple(src) == ("image", 0, "gemini:x", "note", "vi")
        assert c.execute("SELECT COUNT(*) FROM chunks WHERE source_id = 's1'").fetchone()[0] == 1
        assert c.execute("SELECT text FROM source_contents WHERE source_id = 's1'").fetchone()[0] == "nội dung"
        assert c.execute("SELECT kind, cost_usd FROM usage_log").fetchone()[:] == ("ocr", 0.01)
        assert c.execute("SELECT auto_template_id FROM notebooks WHERE id = 'nb'").fetchone()[0] is None
        with c:
            c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                      " VALUES ('s2', 'nb', 'video', 'V', 't', 't')")
            c.execute("INSERT INTO usage_log (created_at, day, kind) VALUES ('t', '2026-12-02', 'transcribe')")
            c.execute("INSERT INTO usage_log (created_at, day, kind) VALUES ('t', '2026-12-02', 'ask')")
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        assert c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
    finally:
        c.close()

def test_migration_030_answer_lang_de_keeps_notebooks(tmp_path):
    """030 dựng lại bảng notebooks (CHECK answer_lang thêm de) và cho đoán lại các nguồn "ngôn ngữ khác"."""
    db = tmp_path / "v29.db"
    assert migrate(db, target=29) == 29
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at, chat_style, chat_length, password_hash,"
                  " embedding, pinned_at, answer_lang, title_locked, auto_template_id) VALUES ('nb', 'Sổ', 't1', 't2',"
                  " 'learning', 'long', 'h', 'local:e5', 'p', 'es', 0, 'tpl')")
        rows = [("s1", "", ""),                                             # "ngôn ngữ khác": có thể là tiếng Đức
                ("s2", "vi", ""),                                           # đã rõ: giữ nguyên
                ("s3", "", "chữ Latin có dấu khác (Đức, Ba Lan, Séc...)"),  # nhãn chung cũ: tính lại
                ("s4", "", "tiếng Nhật"),                                   # nhãn riêng: giữ
                ("s5", "en", None)]
        for sid, doc_lang, note in rows:
            c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
                      " doc_lang, lang_note) VALUES (?, 'nb', 'text', ?, 'ready', 1, 't', 't', ?, ?)",
                      (sid, sid, doc_lang, note))
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at) VALUES ('m1', 'nb', 'user', 'x', 't')")
    cols_before = [r[1] for r in c.execute("PRAGMA table_info(notebooks)")]
    c.close()

    assert migrate(db) >= 30
    c = connect(db)
    try:
        assert [r[1] for r in c.execute("PRAGMA table_info(notebooks)")] == cols_before
        row = c.execute("SELECT title, chat_style, chat_length, password_hash, embedding, pinned_at, answer_lang,"
                        " title_locked, created_at, updated_at, auto_template_id FROM notebooks").fetchone()
        assert tuple(row) == ("Sổ", "learning", "long", "h", "local:e5", "p", "es", 0, "t1", "t2", "tpl")
        got = {r[0]: (r[1], r[2]) for r in c.execute("SELECT id, doc_lang, lang_note FROM sources")}
        assert got == {"s1": (None, None), "s2": ("vi", ""), "s3": (None, None), "s4": (None, "tiếng Nhật"),
                       "s5": ("en", None)}
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with c:
            c.execute("UPDATE notebooks SET answer_lang = 'de'")
        try:
            with c:
                c.execute("UPDATE notebooks SET answer_lang = 'it'")
            raise AssertionError("CHECK answer_lang phải chặn ngôn ngữ lạ")
        except sqlite3.IntegrityError:
            pass
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        assert c.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    finally:
        c.close()
