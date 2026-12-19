-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT, vì phải dựng lại bảng notebooks - nếu để bật,
-- DROP TABLE notebooks sẽ xoá dây chuyền toàn bộ nguồn, đoạn, tin nhắn, ghi chú của mọi notebook.)

-- 1.9.8
-- Ngôn ngữ trả lời thêm tiếng Trung (zh, giản thể) và tiếng Tây Ban Nha (es), cho đủ 5 ngôn ngữ như giao diện.
-- SQLite không sửa được CHECK nên dựng lại bảng như 016 (tạo bảng mới, chép, xoá, đổi tên). Giữ nguyên mọi cột,
-- kiểu, giá trị mặc định, ràng buộc khác và thứ tự cột. Bảng notebooks không có chỉ mục / trigger riêng; các bảng con
-- trỏ tới notebooks(id) theo tên nên vẫn đúng sau khi đổi tên (db.migrate kiểm tra lại foreign_key_check).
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
    embedding           TEXT,
    pinned_at           TEXT,
    answer_lang         TEXT NOT NULL DEFAULT 'auto'
                        CHECK (answer_lang IN ('auto', 'vi', 'en', 'fr', 'zh', 'es'))
);
INSERT INTO notebooks_new (id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model,
                           studio_reasoning, title_locked, chat_style, chat_length, chat_custom_prompt,
                           description, password_hash, embedding, pinned_at, answer_lang)
SELECT id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model, studio_reasoning,
       title_locked, chat_style, chat_length, chat_custom_prompt, description, password_hash, embedding, pinned_at,
       answer_lang
FROM notebooks;
DROP TABLE notebooks;
ALTER TABLE notebooks_new RENAME TO notebooks;

-- Nguồn trước đây bị coi là "ngôn ngữ khác" ('') có thể là tiếng Trung / tiếng Tây Ban Nha (nay nhận ra được):
-- đặt lại NULL để langdetect tính bù khi cần (chỉ đọc 20.000 ký tự đầu mỗi nguồn, không đọc hiểu lại).
UPDATE sources SET doc_lang = NULL WHERE doc_lang = '';
