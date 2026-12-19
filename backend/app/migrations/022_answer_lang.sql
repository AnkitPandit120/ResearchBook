-- Ngôn ngữ trả lời của notebook (menu Tuỳ chỉnh → Ngôn ngữ trả lời), áp dụng cho chat, gợi ý câu hỏi, Studio và cách
-- tìm theo từ khoá: auto = theo ngôn ngữ của câu hỏi (Việt / Anh / Pháp); vi / en / fr = luôn trả lời bằng ngôn ngữ đó.
ALTER TABLE notebooks ADD COLUMN answer_lang TEXT NOT NULL DEFAULT 'auto'
    CHECK (answer_lang IN ('auto', 'vi', 'en', 'fr'));

-- Ngôn ngữ chính của nguồn (app/services/langdetect.py): vi / en / fr, '' = ngôn ngữ khác hoặc không rõ,
-- NULL = chưa phân tích (tính bù khi cần). Dùng để biết câu hỏi có khác ngôn ngữ tài liệu không (dịch câu hỏi để tìm)
-- và để Studio ở chế độ "Mặc định" viết theo ngôn ngữ của tài liệu.
ALTER TABLE sources ADD COLUMN doc_lang TEXT;
