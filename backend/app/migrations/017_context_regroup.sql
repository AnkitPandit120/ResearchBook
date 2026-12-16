-- Đổi cách mã hoá của hai nhóm bộ đọc hiểu (đo 12/2026 bằng scripts/eval_retrieval.py trên 1.008 đoạn, câu hỏi gọi
-- tên chương / mục, tỉ lệ đoạn đúng đứng ĐẦU kết quả):
-- - OpenAI: trước đây đoạn được mã hoá không kèm tiêu đề; nay kèm "Tên nguồn - Chương / Mục" như các hãng khác.
--   text-embedding-3-small: 49% -> 92%.
-- - Đọc theo ngữ cảnh (Voyage Context 4, Perplexity Embed v2 Context): nhóm lớn hơn, bắt đầu ở đầu chương / mục,
--   đầu nhóm là đường dẫn tiêu đề đầy đủ. Voyage Context 4: 73% -> 81%.
--
-- Vector cũ được đổi tên thành "bản mã hoá cũ" (":r1"), KHÔNG xoá: sổ tay đang dùng bộ đó đọc lại ở nền theo cách
-- mới, trong lúc đó vẫn tìm bằng bản cũ; đọc xong thì bản cũ tự được xoá. Các bộ khác không đổi gì.
UPDATE chunk_vectors SET model = model || ':r1'
WHERE (model LIKE 'openai:%'
       OR model LIKE 'voyage:voyage-context-%'
       OR model LIKE 'openrouter:perplexity/pplx-embed-%context%')
  AND model NOT GLOB '*:r[0-9]*';
