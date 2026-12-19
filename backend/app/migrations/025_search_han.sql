-- 1.9.8
-- Tìm kiếm tiếng Trung: tokenizer unicode61 của chunks_fts coi cả một chuỗi chữ Hán liền nhau ("光合作用在叶绿体中进行")
-- là MỘT từ nên gần như không tìm được gì. Từ bản này vi_text.to_search_text chèn dấu cách quanh mỗi chữ Hán (mỗi chữ
-- một từ; câu hỏi tìm theo cụm "光 合 作 用" + các cặp hai chữ, xem vi_text.split_han / retrieval/lexical.py). Viết lại
-- search_text của các đoạn cũ CÓ chữ Hán theo đúng quy tắc của split_han:
--   - sau một chữ Hán thêm " " nếu còn ký tự tiếp theo và ký tự đó không phải khoảng trắng (space, \n, \r, \t);
--   - trước một chữ Hán thêm " " nếu ký tự liền trước không phải chữ Hán và không phải khoảng trắng.
-- Chữ Hán = 〇, U+3400-4DBF, U+4E00-9FFF, U+F900-FAFF, U+20000-2FA1F (đúng vi_text.HAN_CLASS).
-- Trigger chunks_au (migration 001) cập nhật chunks_fts theo (xoá bản cũ, thêm bản mới) nên chỉ mục vẫn khớp với bảng
-- chunks. Đoạn không có chữ Hán (tiếng Việt / Anh / Pháp / Tây Ban Nha...) không bị đụng tới; chunks.content (chỉ mục giữ
-- dấu) giữ nguyên.
--
-- SQLite không có hàm tách ký tự: đi qua từng khối 64 ký tự (đệ quy ngoài), trong mỗi khối đi từng ký tự (đệ quy trong,
-- substr trên khối ngắn nên nhanh); prev = ký tự cuối khối trước, nxt = ký tự đầu khối sau. ~2 µs / ký tự.

CREATE TEMP TABLE _search_han AS
WITH RECURSIVE p(id, prev, blk, nxt, rest, out) AS (
    SELECT id, '', substr(search_text, 1, 64), substr(search_text, 65, 1), substr(search_text, 65), ''
    FROM chunks
    WHERE search_text GLOB '*[〇㐀-䶿一-鿿豈-﫿𠀀-𯨟]*'
    UNION ALL
    SELECT id, substr(blk, -1), substr(rest, 1, 64), substr(rest, 65, 1), substr(rest, 65),
           out || (
               -- q: j = vị trí, pv / cur / nx = ký tự trước / hiện tại / sau, ph = pv là chữ Hán
               WITH RECURSIVE q(j, pv, ph, cur, nx, piece) AS (
                   SELECT 1, p.prev, p.prev GLOB '[〇㐀-䶿一-鿿豈-﫿𠀀-𯨟]', substr(p.blk, 1, 1),
                          coalesce(nullif(substr(p.blk, 2, 1), ''), p.nxt), ''
                   UNION ALL
                   SELECT j + 1, cur, cur GLOB '[〇㐀-䶿一-鿿豈-﫿𠀀-𯨟]', nx,
                          coalesce(nullif(substr(p.blk, j + 2, 1), ''), p.nxt),
                          piece || CASE WHEN cur GLOB '[〇㐀-䶿一-鿿豈-﫿𠀀-𯨟]' THEN
                              CASE WHEN pv <> '' AND NOT ph AND pv NOT IN (' ', char(10), char(13), char(9))
                                   THEN ' ' ELSE '' END
                              || cur
                              || CASE WHEN j < length(p.blk) OR p.nxt <> '' THEN
                                     CASE WHEN nx NOT IN (' ', char(10), char(13), char(9)) THEN ' ' ELSE '' END
                                 ELSE '' END
                          ELSE cur END
                   FROM q WHERE j <= length(p.blk)
               )
               SELECT piece FROM q ORDER BY j DESC LIMIT 1
           )
    FROM p
    WHERE blk <> ''
)
SELECT id, out FROM p WHERE blk = '';

UPDATE chunks
SET search_text = (SELECT out FROM temp._search_han h WHERE h.id = chunks.id)
WHERE id IN (SELECT id FROM temp._search_han);

DROP TABLE temp._search_han;
