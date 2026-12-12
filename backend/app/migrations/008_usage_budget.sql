-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT, vì phải dựng lại bảng sources - nếu để
-- bật, DROP TABLE sources sẽ xoá dây chuyền toàn bộ chunks/source_contents.)

-- 1) Loại nguồn mới: ảnh (đọc chữ bằng AI), PowerPoint, Excel. SQLite không sửa được CHECK
--    nên dựng lại bảng theo quy trình chuẩn của SQLite (tạo bảng mới, chép, xoá, đổi tên).
--    Thêm cột ocr_model: model AI đã dùng để đọc chữ (PDF scan / ảnh).
CREATE TABLE sources_new (
    id              TEXT PRIMARY KEY,
    notebook_id     TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    type            TEXT NOT NULL
                    CHECK (type IN ('pdf', 'docx', 'txt', 'md', 'text', 'url', 'pptx', 'xlsx', 'image')),
    title           TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'processing', 'ready', 'error')),
    enabled         INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    error           TEXT,
    original_name   TEXT,
    url             TEXT,
    file_path       TEXT,
    size_bytes      INTEGER,
    page_count      INTEGER,
    char_count      INTEGER,
    token_estimate  INTEGER,
    ocr_model       TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
INSERT INTO sources_new (id, notebook_id, type, title, status, enabled, error, original_name, url,
                         file_path, size_bytes, page_count, char_count, token_estimate,
                         created_at, updated_at)
SELECT id, notebook_id, type, title, status, enabled, error, original_name, url,
       file_path, size_bytes, page_count, char_count, token_estimate, created_at, updated_at
FROM sources;
DROP TABLE sources;
ALTER TABLE sources_new RENAME TO sources;
CREATE INDEX idx_sources_notebook ON sources(notebook_id, created_at);
CREATE INDEX idx_sources_notebook_enabled ON sources(notebook_id, enabled, status);

-- 2) Nhật ký chi phí: mỗi lần gọi AI (chat, Studio, đọc chữ, embedding) một dòng - để tính tổng
--    theo ngày/tháng, theo model, theo notebook và chặn khi vượt ngân sách trong .env.
CREATE TABLE usage_log (
    id            INTEGER PRIMARY KEY,
    created_at    TEXT NOT NULL,          -- ISO-8601 UTC
    day           TEXT NOT NULL,          -- YYYY-MM-DD theo giờ máy (tính ngân sách ngày/tháng)
    notebook_id   TEXT,                   -- không khoá ngoại: xoá notebook vẫn giữ lịch sử chi phí
    kind          TEXT NOT NULL CHECK (kind IN ('chat', 'studio', 'ocr', 'embedding')),
    model_id      TEXT,
    provider      TEXT,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd      REAL,                   -- NULL = model chưa có giá trong models.json
    credits       REAL                    -- GitHub Copilot: AI credits (không phải USD)
);
CREATE INDEX idx_usage_day ON usage_log(day);

-- 3) Vector embedding của từng đoạn (tìm kiếm theo ý nghĩa). float32 dạng BLOB, độ dài = 1.
--    "model" = "<hãng>:<model>:<số chiều>": đổi model embedding thì vector cũ bị bỏ qua.
CREATE TABLE chunk_vectors (
    chunk_id  INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE,
    model     TEXT NOT NULL,
    vector    BLOB NOT NULL
);
CREATE INDEX idx_chunk_vectors_model ON chunk_vectors(model);
