-- Cài đặt chung của ứng dụng (khoá -> giá trị JSON): model đại diện của từng nhà cung cấp,
-- model tuỳ chỉnh người dùng thêm trong trang Cài đặt.
CREATE TABLE app_settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
