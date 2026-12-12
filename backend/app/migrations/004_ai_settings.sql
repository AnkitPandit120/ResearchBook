-- Lựa chọn model / mức suy luận mặc định theo từng notebook (chat và Studio riêng),
-- phần suy luận của câu trả lời (chỉ để xem lại, không gửi lại cho AI),
-- và liên kết câu trả lời -> câu hỏi (để "Thử lại bằng model khác").
ALTER TABLE notebooks ADD COLUMN chat_model TEXT;
ALTER TABLE notebooks ADD COLUMN chat_reasoning TEXT;
ALTER TABLE notebooks ADD COLUMN studio_model TEXT;
ALTER TABLE notebooks ADD COLUMN studio_reasoning TEXT;

ALTER TABLE messages ADD COLUMN thinking TEXT;
ALTER TABLE messages ADD COLUMN reply_to TEXT;
