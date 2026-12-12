-- Cấu hình cuộc trò chuyện của từng notebook (nút "Tuỳ chỉnh" cạnh "Xoá cuộc trò chuyện"):
-- chat_style  : default (trả lời bình thường) | learning (hướng dẫn học tập) | custom (chỉ dẫn riêng)
-- chat_length : short (ngắn hơn) | default (vừa) | long (dài hơn)
-- chat_custom_prompt : chỉ dẫn riêng của người dùng khi chat_style = custom (Markdown, tối đa 10.000 ký tự)
ALTER TABLE notebooks ADD COLUMN chat_style TEXT NOT NULL DEFAULT 'default'
    CHECK (chat_style IN ('default', 'learning', 'custom'));
ALTER TABLE notebooks ADD COLUMN chat_length TEXT NOT NULL DEFAULT 'default'
    CHECK (chat_length IN ('short', 'default', 'long'));
ALTER TABLE notebooks ADD COLUMN chat_custom_prompt TEXT;
