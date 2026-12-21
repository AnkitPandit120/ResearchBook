-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT như 029 / 030 / 032 - dựng lại bảng thì không để DROP TABLE kéo
-- theo xoá dây chuyền; hiện chưa bảng nào trỏ tới notes(id), nhưng giữ cùng một cách làm cho chắc.)

-- Loại ghi chú mới của Studio: Báo cáo (report) và Bản trình bày (presentation), thêm vào các loại đã có (kể cả
-- 'custom' của 027). SQLite không sửa được CHECK nên dựng lại bảng như 013 / 020 / 027 (tạo bảng mới, chép, xoá, đổi
-- tên). Giữ nguyên mọi cột, kiểu, giá trị mặc định, khoá ngoại (notebooks: xoá dây chuyền; messages: đặt NULL), thứ tự
-- cột và hai chỉ mục; bảng notes không có trigger. db.migrate kiểm tra lại foreign_key_check sau khi chạy.
CREATE TABLE notes_new (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'manual'
                CHECK (kind IN ('manual', 'chat', 'summary', 'faq', 'outline', 'timeline',
                                'briefing', 'study_guide', 'quiz', 'mindmap', 'flashcards', 'audio', 'custom',
                                'report', 'presentation')),
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    citations   TEXT,
    message_id  TEXT REFERENCES messages(id) ON DELETE SET NULL,
    meta        TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

INSERT INTO notes_new (id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at)
SELECT id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at FROM notes;

DROP TABLE notes;
ALTER TABLE notes_new RENAME TO notes;

CREATE INDEX idx_notes_notebook ON notes(notebook_id, updated_at);
CREATE INDEX idx_notes_message ON notes(message_id);
