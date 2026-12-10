CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (account_type IN ('admin')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE links ADD COLUMN creator_id INTEGER REFERENCES users (id);
ALTER TABLE links ADD COLUMN holder_id INTEGER REFERENCES users (id);