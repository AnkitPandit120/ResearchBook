-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT, vì phải dựng lại bảng notebooks - nếu để bật,
-- DROP TABLE notebooks sẽ xoá dây chuyền toàn bộ nguồn, đoạn, tin nhắn, ghi chú của mọi notebook.)

-- Độ dài câu trả lời thêm mức "adaptive" (Linh hoạt): AI tự đo độ dài theo từng câu hỏi. SQLite không
-- sửa được CHECK nên dựng lại bảng theo quy trình chuẩn (tạo bảng mới, chép, xoá, đổi tên). Giữ nguyên
-- mọi cột, kiểu, giá trị mặc định và ràng buộc khác.
CREATE TABLE notebooks_new (
    id                  TEXT PRIMARY KEY,
    title               TEXT NOT NULL,
    emoji               TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    chat_model          TEXT,
    chat_reasoning      TEXT,
    studio_model        TEXT,
    studio_reasoning    TEXT,
    title_locked        INTEGER NOT NULL DEFAULT 0 CHECK (title_locked IN (0, 1)),
    chat_style          TEXT NOT NULL DEFAULT 'default'
                        CHECK (chat_style IN ('default', 'learning', 'custom')),
    chat_length         TEXT NOT NULL DEFAULT 'default'
                        CHECK (chat_length IN ('short', 'default', 'long', 'adaptive')),
    chat_custom_prompt  TEXT,
    description         TEXT,
    password_hash       TEXT,
    embedding           TEXT
);
INSERT INTO notebooks_new (id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model,
                           studio_reasoning, title_locked, chat_style, chat_length, chat_custom_prompt,
                           description, password_hash, embedding)
SELECT id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model, studio_reasoning,
       title_locked, chat_style, chat_length, chat_custom_prompt, description, password_hash, embedding
FROM notebooks;
DROP TABLE notebooks;
ALTER TABLE notebooks_new RENAME TO notebooks;
