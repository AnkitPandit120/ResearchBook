-- Câu hỏi gợi ý (JSON ["...", "...", "..."]) đi kèm mỗi câu trả lời của AI.
ALTER TABLE messages ADD COLUMN suggestions TEXT;
CREATE INDEX idx_notes_message ON notes(message_id);
