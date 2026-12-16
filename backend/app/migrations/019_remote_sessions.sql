-- Phiên đăng nhập từ điện thoại (Cài đặt → Điện thoại). Chỉ lưu mã băm SHA-256 của vé (cookie), không lưu vé.
CREATE TABLE remote_sessions (
    id          TEXT PRIMARY KEY,
    token_hash  TEXT NOT NULL UNIQUE,
    user_agent  TEXT,
    ip          TEXT,
    created_at  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
