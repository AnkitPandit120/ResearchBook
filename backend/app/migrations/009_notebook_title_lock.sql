-- Khoá tiêu đề sổ tay sau khi người dùng tự sửa tên hoặc sau khi AI đặt tên ở nguồn đầu tiên.
ALTER TABLE notebooks ADD COLUMN title_locked INTEGER NOT NULL DEFAULT 0 CHECK (title_locked IN (0, 1));

UPDATE notebooks
SET title_locked = 1
WHERE title != 'Notebook chưa đặt tên'
   OR EXISTS (SELECT 1 FROM sources s WHERE s.notebook_id = notebooks.id);
