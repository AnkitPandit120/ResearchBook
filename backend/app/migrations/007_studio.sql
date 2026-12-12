-- Studio: thêm loại ghi chú "study_guide" và thông tin về lần tạo (model, mức suy luận,
-- token, cách tạo: một lượt hay gộp nhiều phần). SQLite không sửa được CHECK nên dựng lại bảng.
-- (Lệnh PRAGMA foreign_keys không có tác dụng trong transaction; bảng notes chỉ được các
-- bảng khác tham chiếu tới thì mới cần tắt, mà không bảng nào tham chiếu notes.)

CREATE TABLE notes_new (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'manual'
                CHECK (kind IN ('manual', 'chat', 'summary', 'faq', 'outline', 'timeline',
                                'briefing', 'study_guide')),
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    citations   TEXT,
    message_id  TEXT REFERENCES messages(id) ON DELETE SET NULL,
    meta        TEXT,           -- JSON: {model_id, reasoning, usage, strategy, sources...}
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

INSERT INTO notes_new (id, notebook_id, kind, title, content, citations, message_id, created_at, updated_at)
SELECT id, notebook_id, kind, title, content, citations, message_id, created_at, updated_at FROM notes;

DROP TABLE notes;
ALTER TABLE notes_new RENAME TO notes;

CREATE INDEX idx_notes_notebook ON notes(notebook_id, updated_at);
CREATE INDEX idx_notes_message ON notes(message_id);
