-- ResearchBook - schema khởi tạo (version 1)
-- Thời gian lưu dạng ISO-8601 UTC, ví dụ 2026-11-16T08:30:00.123Z
-- ID dạng uuid4 hex (TEXT), riêng chunks dùng INTEGER để làm rowid cho FTS5.

CREATE TABLE notebooks (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    emoji       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE sources (
    id              TEXT PRIMARY KEY,
    notebook_id     TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    type            TEXT NOT NULL CHECK (type IN ('pdf', 'docx', 'txt', 'md', 'text', 'url')),
    title           TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'processing', 'ready', 'error')),
    enabled         INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    error           TEXT,
    original_name   TEXT,           -- tên file người dùng tải lên
    url             TEXT,           -- với type = 'url'
    file_path       TEXT,           -- đường dẫn tương đối trong data/uploads
    size_bytes      INTEGER,
    page_count      INTEGER,
    char_count      INTEGER,
    token_estimate  INTEGER,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX idx_sources_notebook ON sources(notebook_id, created_at);

-- Văn bản đầy đủ đã trích xuất, tách riêng để truy vấn danh sách nguồn nhẹ.
CREATE TABLE source_contents (
    source_id   TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,
    page_map    TEXT            -- JSON [[char_offset, page_no], ...] cho PDF
);

CREATE TABLE chunks (
    id              INTEGER PRIMARY KEY,
    source_id       TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    notebook_id     TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,       -- thứ tự đoạn trong nguồn (0, 1, 2...)
    content         TEXT NOT NULL,          -- văn bản gốc, dùng để hiển thị/gửi AI
    search_text     TEXT NOT NULL,          -- bản chuẩn hoá cho FTS (đ -> d, ...)
    page            INTEGER,                -- số trang (PDF), NULL nếu không có
    heading         TEXT,                   -- tiêu đề mục gần nhất, nếu có
    char_start      INTEGER NOT NULL,       -- vị trí trong source_contents.text
    char_end        INTEGER NOT NULL,
    token_estimate  INTEGER,
    UNIQUE (source_id, position)
);
CREATE INDEX idx_chunks_notebook ON chunks(notebook_id);

-- FTS5 dạng external-content: chỉ lưu chỉ mục, dữ liệu nằm ở bảng chunks.
-- remove_diacritics 2 bỏ dấu tiếng Việt (á, ệ, ở...); riêng đ/Đ không phải
-- dấu nên được đổi thành d ở cột search_text trước khi ghi.
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    search_text,
    content = 'chunks',
    content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, search_text) VALUES (new.id, new.search_text);
END;
CREATE TRIGGER chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, search_text)
    VALUES ('delete', old.id, old.search_text);
END;
CREATE TRIGGER chunks_au AFTER UPDATE OF search_text ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, search_text)
    VALUES ('delete', old.id, old.search_text);
    INSERT INTO chunks_fts(rowid, search_text) VALUES (new.id, new.search_text);
END;

CREATE TABLE messages (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT NOT NULL,
    citations   TEXT,           -- JSON [{n, chunk_id, source_id, source_title, page, quote}]
    model_id    TEXT,           -- ví dụ "gemini:gemini-2.5-flash"
    reasoning   TEXT,           -- off | low | medium | high
    status      TEXT NOT NULL DEFAULT 'done'
                CHECK (status IN ('streaming', 'done', 'error', 'stopped')),
    usage       TEXT,           -- JSON số token vào/ra
    created_at  TEXT NOT NULL
);
CREATE INDEX idx_messages_notebook ON messages(notebook_id, created_at);

CREATE TABLE notes (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL DEFAULT 'manual'
                CHECK (kind IN ('manual', 'chat', 'summary', 'faq', 'outline', 'timeline', 'briefing')),
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,  -- markdown, giữ nguyên các [n]
    citations   TEXT,           -- JSON như messages.citations
    message_id  TEXT REFERENCES messages(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_notes_notebook ON notes(notebook_id, updated_at);
