-- Tìm kiếm tiếng Đức: chữ ß (và chữ hoa ẞ) không phải "chữ + dấu" nên chỉ mục không dấu (chunks_fts, tokenizer
-- unicode61 remove_diacritics 2) giữ nguyên "straße" -> người gõ "Strasse" (bàn phím không có ß, cách viết Thuỵ Sĩ)
-- không tìm ra "Straße" và ngược lại. Từ bản này vi_text.to_search_text đổi ß -> ss, ẞ -> SS (ä ö ü là chữ + dấu nên
-- tokenizer tự bỏ dấu như trước). Viết lại search_text của các đoạn cũ có những chữ này; trigger chunks_au (migration
-- 001) cập nhật chunks_fts theo (xoá bản cũ, thêm bản mới) nên chỉ mục vẫn khớp với bảng chunks. Đổi ß trước hay sau
-- khi tách chữ Hán (migration 025) cho cùng kết quả (ß / ss đều không phải chữ Hán, không phải khoảng trắng). Đoạn không
-- có ß / ẞ (tiếng Việt, Anh, Pháp...) không bị đụng tới; chunks.content (chỉ mục giữ dấu) giữ nguyên.
UPDATE chunks
SET search_text = replace(replace(search_text, 'ß', 'ss'), 'ẞ', 'SS')
WHERE instr(search_text, 'ß') > 0 OR instr(search_text, 'ẞ') > 0;
