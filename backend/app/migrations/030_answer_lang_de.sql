-- researchbook: foreign_keys=off
-- (Dòng trên: chạy migration này với khoá ngoại TẮT, vì phải dựng lại bảng notebooks - nếu để bật,
-- DROP TABLE notebooks sẽ xoá dây chuyền toàn bộ nguồn, đoạn, tin nhắn, ghi chú của mọi notebook.)

-- Ngôn ngữ trả lời thêm tiếng Đức (de), cho đủ 6 ngôn ngữ như giao diện.
-- SQLite không sửa được CHECK nên dựng lại bảng như 024 (tạo bảng mới, chép, xoá, đổi tên). Giữ nguyên mọi cột,
-- kiểu, giá trị mặc định, ràng buộc khác và thứ tự cột (auto_template_id: thêm ở 028 bằng ALTER TABLE nên nằm cuối). Bảng notebooks không có chỉ mục / trigger riêng; các bảng con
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
                        CHECK (answer_lang IN ('auto', 'vi', 'en', 'fr', 'zh', 'es', 'de')),
    auto_template_id    TEXT
);
INSERT INTO notebooks_new (id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model,
                           studio_reasoning, title_locked, chat_style, chat_length, chat_custom_prompt,
                           description, password_hash, embedding, pinned_at, answer_lang, auto_template_id)
SELECT id, title, emoji, created_at, updated_at, chat_model, chat_reasoning, studio_model, studio_reasoning,
       title_locked, chat_style, chat_length, chat_custom_prompt, description, password_hash, embedding, pinned_at,
       answer_lang, auto_template_id
FROM notebooks;
DROP TABLE notebooks;
ALTER TABLE notebooks_new RENAME TO notebooks;

-- Nguồn trước đây là "ngôn ngữ khác" (doc_lang '') có thể là tiếng Đức (nay nhận ra được). Chữ nước ngoài của nguồn
-- (lang_note, để gợi ý bộ đọc hiểu Nâng cao) cũng tính lại cho các nguồn này và các nguồn từng ghi nhãn chung "chữ
-- Latin có dấu khác": tài liệu tiếng Đức nay có nhãn riêng (services/doclang.py). Đặt NULL để tính bù khi cần (chỉ
-- đọc phần đầu mỗi nguồn, không đọc hiểu lại). lang_note phải đặt trước, khi doc_lang còn là ''.
UPDATE sources SET lang_note = NULL
WHERE (COALESCE(lang_note, '') = '' AND COALESCE(doc_lang, '') = '')
   OR lang_note = 'chữ Latin có dấu khác (Đức, Ba Lan, Séc...)';
UPDATE sources SET doc_lang = NULL WHERE doc_lang = '';
