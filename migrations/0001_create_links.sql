CREATE TABLE links (
    code       TEXT PRIMARY KEY,
    repo_owner TEXT NOT NULL COLLATE NOCASE,
    repo_name  TEXT NOT NULL COLLATE NOCASE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (repo_owner, repo_name)
);