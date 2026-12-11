import hashlib
import secrets

SESSION_LENGTH = "+12 hours"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    sql = (
        "INSERT INTO sessions (token_hash, user_id, expires_at) "
        "VALUES (?, ?, datetime('now', ?))"
    )
    await db.prepare(sql).bind(hash_token(token), user_id, SESSION_LENGTH).run()
    return token


async def find_session_user(db, token: str) -> int | None:
    sql = (
        "SELECT user_id FROM sessions "
        "WHERE token_hash = ? AND expires_at > datetime('now')"
    )
    return await db.prepare(sql).bind(hash_token(token)).first("user_id")


async def delete_session(db, token: str) -> None:
    sql = "DELETE FROM sessions WHERE token_hash = ?"
    await db.prepare(sql).bind(hash_token(token)).run()


async def end_all_sessions(db, user_id: int) -> None:
    sql = "DELETE FROM sessions WHERE user_id = ?"
    await db.prepare(sql).bind(user_id).run()