-- Chỉ mục FTS5 thứ hai, GIỮ DẤU tiếng Việt, đánh trên chunks.content.
--
-- chunks_fts (có sẵn, bỏ dấu)  : "ban" khớp bán/bàn/bạn/bản... -> không bỏ sót.
-- chunks_fts_exact (mới, giữ dấu): "bán" chỉ khớp "bán"          -> xếp hạng chính xác.
-- Truy xuất kết hợp điểm của cả hai (xem services/retrieval.py).

CREATE VIRTUAL TABLE chunks_fts_exact USING fts5(
    content,
    content = 'chunks',
    content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 0'
);

-- Đánh chỉ mục cho các chunk đã có.
INSERT INTO chunks_fts_exact(chunks_fts_exact) VALUES ('rebuild');

CREATE TRIGGER chunks_exact_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts_exact(rowid, content) VALUES (new.id, new.content);
END;
CREATE TRIGGER chunks_exact_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts_exact(chunks_fts_exact, rowid, content)
    VALUES ('delete', old.id, old.content);
END;
CREATE TRIGGER chunks_exact_au AFTER UPDATE OF content ON chunks BEGIN
    INSERT INTO chunks_fts_exact(chunks_fts_exact, rowid, content)
    VALUES ('delete', old.id, old.content);
    INSERT INTO chunks_fts_exact(rowid, content) VALUES (new.id, new.content);
END;

-- Truy xuất luôn lọc theo nguồn đang bật trong một notebook.
CREATE INDEX idx_sources_notebook_enabled ON sources(notebook_id, enabled, status);
