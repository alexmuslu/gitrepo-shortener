CREATE TABLE email_changes (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    asked_by INTEGER NOT NULL REFERENCES users (id),
    new_email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL
);

DROP TRIGGER clean_up_deleted_user;

CREATE TRIGGER clean_up_deleted_user
BEFORE DELETE ON users
FOR EACH ROW
BEGIN
    UPDATE links SET creator_id = NULL WHERE creator_id = OLD.id;
    UPDATE links SET holder_id = NULL WHERE holder_id = OLD.id;
    DELETE FROM sessions WHERE user_id = OLD.id;
    DELETE FROM login_codes WHERE user_id = OLD.id;
    DELETE FROM trusted_devices WHERE user_id = OLD.id;
    DELETE FROM backup_codes WHERE user_id = OLD.id;
    DELETE FROM invites WHERE user_id = OLD.id;
    DELETE FROM email_changes WHERE user_id = OLD.id OR asked_by = OLD.id;
END;