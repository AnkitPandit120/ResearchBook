CREATE TABLE usage_log_new (
    id            INTEGER PRIMARY KEY,
    created_at    TEXT NOT NULL,
    day           TEXT NOT NULL,
    notebook_id   TEXT,
    kind          TEXT NOT NULL CHECK (kind IN ('chat', 'studio', 'ocr', 'embedding', 'ask', 'transcribe')),
    model_id      TEXT,
    provider      TEXT,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd      REAL,
    credits       REAL
);

INSERT INTO usage_log_new (id, created_at, day, notebook_id, kind, model_id, provider, input_tokens, output_tokens,
                           cached_tokens, cost_usd, credits)
SELECT id, created_at, day, notebook_id, kind, model_id, provider, input_tokens, output_tokens,
       cached_tokens, cost_usd, credits
FROM usage_log;

DROP TABLE usage_log;
ALTER TABLE usage_log_new RENAME TO usage_log;
CREATE INDEX idx_usage_day ON usage_log(day);

ALTER TABLE notebooks ADD COLUMN auto_template_id TEXT;
