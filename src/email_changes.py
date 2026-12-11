import hmac
import json
import secrets

from sessions import hash_token
from two_step import CODE_LENGTH, MAX_ATTEMPTS, new_code

OPEN_CHANGE = "token_hash = ? AND expires_at > datetime('now') AND attempts < ?"


def code_hash(token: str, code: str, which: str) -> str:
    return hash_token(f"{token}:{which}:{code}")


async def start_email_change(
    db, user_id: int, asked_by: int, new_email: str, old_code: bool
) -> tuple[str, str, str | None]:
    sql = "DELETE FROM email_changes WHERE user_id = ? AND asked_by = ?"
    await db.prepare(sql).bind(user_id, asked_by).run()
    token = secrets.token_urlsafe(32)
    code = new_code()
    second = new_code() if old_code else None
    sql = (
        "INSERT INTO email_changes "
        "(token_hash, user_id, asked_by, new_email, code_hash, old_code_hash, "
        "expires_at) VALUES (?, ?, ?, ?, ?, ?, datetime('now', ?))"
    )
    await db.prepare(sql).bind(
        hash_token(token),
        user_id,
        asked_by,
        new_email,
        code_hash(token, code, "new"),
        code_hash(token, second, "old") if second else None,
        CODE_LENGTH,
    ).run()
    return token, code, second


def matches(stored: str | None, token: str, code: str, which: str) -> bool:
    if stored is None:
        return True
    return hmac.compare_digest(stored, code_hash(token, code, which))


async def finish_email_change(
    db, token: str, code: str, old_code: str, asked_by: int
) -> tuple[int, str] | None:
    token_hash = hash_token(token)
    sql = (
        "SELECT json_object('user_id', user_id, 'asked_by', asked_by, "
        "'new_email', new_email, 'code_hash', code_hash, "
        "'old_code_hash', old_code_hash) AS row "
        "FROM email_changes WHERE " + OPEN_CHANGE
    )
    row = await db.prepare(sql).bind(token_hash, MAX_ATTEMPTS).first("row")
    if row is None:
        return None
    change = json.loads(row)
    if change["asked_by"] != asked_by:
        return None
    new_ok = matches(change["code_hash"], token, code, "new")
    old_ok = matches(change["old_code_hash"], token, old_code, "old")
    if not (new_ok and old_ok):
        sql = "UPDATE email_changes SET attempts = attempts + 1 WHERE token_hash = ?"
        await db.prepare(sql).bind(token_hash).run()
        return None
    sql = "DELETE FROM email_changes WHERE token_hash = ?"
    await db.prepare(sql).bind(token_hash).run()
    return change["user_id"], change["new_email"]