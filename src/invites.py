import secrets

from passwords import hash_password
from sessions import hash_token

INVITE_LENGTH = "+48 hours"


async def cancel_invite(db, user_id: int) -> None:
    await db.prepare("DELETE FROM invites WHERE user_id = ?").bind(user_id).run()


async def create_invite(db, user_id: int) -> str:
    await cancel_invite(db, user_id)
    token = secrets.token_urlsafe(32)
    sql = (
        "INSERT INTO invites (token_hash, user_id, expires_at) "
        "VALUES (?, ?, datetime('now', ?))"
    )
    await db.prepare(sql).bind(hash_token(token), user_id, INVITE_LENGTH).run()
    return token


async def invited_user(db, token: str) -> int | None:
    sql = (
        "SELECT user_id FROM invites "
        "WHERE token_hash = ? AND expires_at > datetime('now')"
    )
    return await db.prepare(sql).bind(hash_token(token)).first("user_id")


async def accept_invite(db, token: str, password: str) -> bool:
    user_id = await invited_user(db, token)
    if user_id is None:
        return False
    sql = "UPDATE users SET password_hash = ? WHERE id = ?"
    await db.prepare(sql).bind(hash_password(password), user_id).run()
    await db.prepare("DELETE FROM invites WHERE user_id = ?").bind(user_id).run()
    return True