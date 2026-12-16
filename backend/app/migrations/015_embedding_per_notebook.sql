-- Bộ đọc hiểu (embedding) riêng cho từng sổ tay, và mỗi bộ giữ phần mình đã đọc.
--
-- 1) chunk_vectors: khoá chính (đoạn, định danh vector) thay vì chỉ (đoạn). Trước đây mỗi đoạn chỉ
--    giữ MỘT vector nên đổi bộ đọc hiểu là ghi đè, đổi qua lại A -> B -> A phải đọc (và trả tiền) lại.
--    Giờ vector của từng bộ được giữ riêng; xoá nguồn thì vector của mọi bộ bị xoá theo (khoá ngoại).
--    Bảng không có bảng con nào trỏ tới nên dựng lại an toàn khi khoá ngoại vẫn bật.
CREATE TABLE chunk_vectors_new (
    chunk_id  INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    model     TEXT NOT NULL,
    vector    BLOB NOT NULL,
    PRIMARY KEY (chunk_id, model)
);
INSERT INTO chunk_vectors_new (chunk_id, model, vector) SELECT chunk_id, model, vector FROM chunk_vectors;
DROP TABLE chunk_vectors;
ALTER TABLE chunk_vectors_new RENAME TO chunk_vectors;
CREATE INDEX idx_chunk_vectors_model ON chunk_vectors(model);

-- 2) Bộ đọc hiểu sổ tay đang chọn: "local" (chạy trên máy) hoặc "<hãng>:<model>",
--    vd. "openai:text-embedding-3-large". NULL = dùng bộ mặc định của ứng dụng.
ALTER TABLE notebooks ADD COLUMN embedding TEXT;
