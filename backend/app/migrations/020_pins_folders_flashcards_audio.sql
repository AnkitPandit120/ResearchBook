-- 1.9.2
-- 1) Ghim notebook: notebook đã ghim đứng đầu danh sách (pinned_at = lúc ghim, NULL = không ghim).
ALTER TABLE notebooks ADD COLUMN pinned_at TEXT;

-- 2) Thư mục nguồn: mỗi notebook tự tạo thư mục; một nguồn có thể nằm trong nhiều thư mục (như nhãn).
CREATE TABLE source_folders (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    position    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);
CREATE INDEX idx_source_folders_notebook ON source_folders(notebook_id, position);

CREATE TABLE source_folder_items (
    folder_id   TEXT NOT NULL REFERENCES source_folders(id) ON DELETE CASCADE,
    source_id   TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    PRIMARY KEY (folder_id, source_id)
);
CREATE INDEX idx_source_folder_items_source ON source_folder_items(source_id);

-- 3) Studio: thêm loại ghi chú "flashcards" (Thẻ ghi nhớ) và "audio" (Tóm tắt dạng âm thanh).
-- SQLite không sửa được CHECK nên dựng lại bảng notes (như 013), giữ nguyên dữ liệu.
CREATE TABLE notes_new (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'manual'
                CHECK (kind IN ('manual', 'chat', 'summary', 'faq', 'outline', 'timeline',
                                'briefing', 'study_guide', 'quiz', 'mindmap', 'flashcards', 'audio')),
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    citations   TEXT,
    message_id  TEXT REFERENCES messages(id) ON DELETE SET NULL,
    meta        TEXT,           -- JSON: {model_id, reasoning, usage, strategy, topic, count, audio...}
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

INSERT INTO notes_new (id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at)
SELECT id, notebook_id, kind, title, content, citations, message_id, meta, created_at, updated_at FROM notes;

DROP TABLE notes;
ALTER TABLE notes_new RENAME TO notes;

CREATE INDEX idx_notes_notebook ON notes(notebook_id, updated_at);
CREATE INDEX idx_notes_message ON notes(message_id);
