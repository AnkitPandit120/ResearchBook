CREATE TABLE chat_sessions (
    id          TEXT PRIMARY KEY,
    notebook_id TEXT NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    title       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_chat_sessions_notebook ON chat_sessions(notebook_id, updated_at);

ALTER TABLE messages ADD COLUMN session_id TEXT REFERENCES chat_sessions(id) ON DELETE CASCADE;

INSERT INTO chat_sessions (id, notebook_id, title, created_at, updated_at)
SELECT lower(hex(randomblob(16))), m.notebook_id,
       (SELECT substr(trim(replace(replace(u.content, char(10), ' '), char(13), ' ')), 1, 80)
          FROM messages u WHERE u.notebook_id = m.notebook_id AND u.role = 'user'
         ORDER BY u.created_at, u.rowid LIMIT 1),
       MIN(m.created_at), MAX(m.created_at)
  FROM messages m
 GROUP BY m.notebook_id;

UPDATE messages SET session_id = (SELECT s.id FROM chat_sessions s WHERE s.notebook_id = messages.notebook_id);

CREATE INDEX idx_messages_session ON messages(session_id, created_at);
