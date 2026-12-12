-- Mô tả notebook (hiện ở khung trò chuyện khi chưa hỏi gì) và mật khẩu bảo vệ notebook.
-- password_hash: mã băm PBKDF2-SHA256 có muối ("pbkdf2_sha256$<vòng lặp>$<muối>$<băm>"), KHÔNG lưu mật khẩu gốc.
-- NULL = notebook không đặt mật khẩu.
ALTER TABLE notebooks ADD COLUMN description TEXT;
ALTER TABLE notebooks ADD COLUMN password_hash TEXT;
