-- Nhãn trang in trên PDF (vd. ["i","ii","1","2"...]) khi khác số thứ tự trang.
-- NULL = số trang gốc trùng số thứ tự (1, 2, 3...).
ALTER TABLE source_contents ADD COLUMN page_labels TEXT;
