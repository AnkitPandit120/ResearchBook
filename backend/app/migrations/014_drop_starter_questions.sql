-- Bỏ tính năng "3 câu hỏi gợi ý theo nguồn" ở khung trò chuyện trống (gợi ý sau mỗi câu trả lời vẫn giữ).
-- SQLite >= 3.35 hỗ trợ DROP COLUMN (Python 3.10+ trên Windows đi kèm SQLite mới hơn nhiều).
ALTER TABLE notebooks DROP COLUMN starter_questions;
