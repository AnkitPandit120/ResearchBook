-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT, vì phải dựng lại bảng sources - nếu để bật,
-- DROP TABLE sources sẽ xoá dây chuyền toàn bộ chunks / source_contents / thư mục của nguồn.)

-- Loại nguồn mới: sách EPUB, tệp HTML (.html / .htm), OpenDocument văn bản / bảng tính / trình chiếu
-- (.odt / .ods / .odp), thêm vào các loại đã có (kể cả âm thanh / video của 029). SQLite không sửa được CHECK nên
-- dựng lại bảng như 008 / 029 (tạo bảng mới, chép, xoá, đổi tên).
-- Giữ nguyên mọi cột, kiểu, giá trị mặc định, ràng buộc khác và thứ tự cột (lang_note, doc_lang thêm sau bằng
-- ALTER TABLE nên nằm cuối). Các bảng con trỏ tới sources(id) theo tên nên vẫn đúng sau khi đổi tên (db.migrate
-- kiểm tra lại foreign_key_check); trigger FTS nằm trên bảng chunks, không bị ảnh hưởng.
CREATE TABLE sources_new (
    id              TEXT PRIMARY KEY,
    notebook_id     TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    type            TEXT NOT NULL
                    CHECK (type IN ('pdf', 'docx', 'txt', 'md', 'text', 'url', 'pptx', 'xlsx', 'image',
                                    'audio', 'video', 'epub', 'html', 'odt', 'ods', 'odp')),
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
    updated_at      TEXT NOT NULL,
    lang_note       TEXT,
    doc_lang        TEXT
);
INSERT INTO sources_new (id, notebook_id, type, title, status, enabled, error, original_name, url, file_path,
                         size_bytes, page_count, char_count, token_estimate, ocr_model, created_at, updated_at,
                         lang_note, doc_lang)
SELECT id, notebook_id, type, title, status, enabled, error, original_name, url, file_path,
       size_bytes, page_count, char_count, token_estimate, ocr_model, created_at, updated_at,
       lang_note, doc_lang
FROM sources;
DROP TABLE sources;
ALTER TABLE sources_new RENAME TO sources;
CREATE INDEX idx_sources_notebook ON sources(notebook_id, created_at);
CREATE INDEX idx_sources_notebook_enabled ON sources(notebook_id, enabled, status);
