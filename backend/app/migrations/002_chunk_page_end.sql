-- Một chunk có thể kéo dài qua 2 trang PDF: lưu thêm trang kết thúc
-- để trích dẫn hiển thị "tr. 3-4".
ALTER TABLE chunks ADD COLUMN page_end INTEGER;
