-- Studio: thêm loại ghi chú "quiz" (Bài kiểm tra trắc nghiệm) và "mindmap" (Sơ đồ tư duy).
-- SQLite không sửa được CHECK nên dựng lại bảng notes, giữ nguyên toàn bộ dữ liệu (kể cả meta).
-- Không bảng nào tham chiếu tới notes nên không cần tắt khoá ngoại.

CREATE TABLE notes_new (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'manual'
                CHECK (kind IN ('manual', 'chat', 'summary', 'faq', 'outline', 'timeline',
                                'briefing', 'study_guide', 'quiz', 'mindmap')),
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    citations   TEXT,
    message_id  TEXT REFERENCES messages(id) ON DELETE SET NULL,
    meta        TEXT,           -- JSON: {model_id, reasoning, usage, strategy, topic, count...}
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

INSERT INTO notes_new (id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at)
SELECT id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at FROM notes;

DROP TABLE notes;
ALTER TABLE notes_new RENAME TO notes;

CREATE INDEX idx_notes_notebook ON notes(notebook_id, updated_at);
CREATE INDEX idx_notes_message ON notes(message_id);

-- Khung trò chuyện trống: 3 câu hỏi gợi ý dựa theo nguồn (đã bỏ ở 014, giữ lại để bản đã chạy 013 khớp).
ALTER TABLE notebooks ADD COLUMN starter_questions TEXT;
