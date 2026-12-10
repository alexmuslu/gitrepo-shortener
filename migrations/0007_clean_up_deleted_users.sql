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
END;