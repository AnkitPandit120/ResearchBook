-- 1.9.5
-- Tìm kiếm tiếng Pháp: chữ ghép œ / æ ("cœur", "œuvre", "ex æquo") không phải "chữ + dấu" nên chỉ mục không dấu
-- (chunks_fts, tokenizer unicode61 remove_diacritics 2) không tự tách -> người gõ "coeur" không tìm ra "cœur". Từ bản
-- này vi_text.to_search_text đổi œ -> oe, æ -> ae, và dấu nháy dạng chữ cái ʼ (U+02BC, FTS coi là một phần của từ:
-- "lʼécole" thành một từ) -> dấu nháy thường. Viết lại search_text của các đoạn cũ có những chữ này; trigger chunks_au
-- (migration 001) cập nhật chunks_fts theo (xoá bản cũ, thêm bản mới) nên chỉ mục vẫn khớp với bảng chunks.
-- Văn bản tiếng Việt không có các chữ này: các đoạn khác không bị đụng tới. chunks.content (chỉ mục giữ dấu) giữ nguyên.
UPDATE chunks
SET search_text = replace(replace(replace(replace(replace(
        search_text, 'œ', 'oe'), 'Œ', 'OE'), 'æ', 'ae'), 'Æ', 'AE'), char(700), '''')
WHERE instr(search_text, 'œ') > 0 OR instr(search_text, 'Œ') > 0 OR instr(search_text, 'æ') > 0
   OR instr(search_text, 'Æ') > 0 OR instr(search_text, char(700)) > 0;
