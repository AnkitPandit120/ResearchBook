-- Chữ viết nước ngoài chính của nguồn (vd. "tiếng Nhật"), để gợi ý bộ đọc hiểu đa ngôn ngữ đúng lúc.
-- NULL = chưa phân tích (tính bù khi cần), '' = (gần như) chỉ tiếng Việt / tiếng Anh. Xem app/retrieval/vien.py.
ALTER TABLE sources ADD COLUMN lang_note TEXT;
