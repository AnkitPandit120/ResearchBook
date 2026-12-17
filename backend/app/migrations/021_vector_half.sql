-- 1.9.3
-- Nén dữ liệu đọc hiểu (Cài đặt → Lưu trữ): vector có thể lưu dạng float16 (nửa dung lượng) thay vì float32.
-- half = 1: vector lưu float16; 0: float32 như cũ. Ghi theo từng dòng nên lúc đang chuyển đổi (hoặc một lượt đọc hiểu
-- bắt đầu trước khi người dùng gạt nút) hai dạng nằm lẫn nhau vẫn đọc đúng.
ALTER TABLE chunk_vectors ADD COLUMN half INTEGER NOT NULL DEFAULT 0;
