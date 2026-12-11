import hmac
import secrets

from backup_codes import use_backup_code
from sessions import hash_token

CODE_LENGTH = "+10 minutes"
TRUST_LENGTH = "+30 days"
MAX_ATTEMPTS = 5

OPEN_CHECK = (
    "token_hash = ? AND purpose = ? AND expires_at > datetime('now') AND attempts < ?"
)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


async def start_login_check(
    db, user_id: int, purpose: str = "login"
) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    code = new_code()
    sql = (
        "INSERT INTO login_codes (token_hash, user_id, code_hash, purpose, expires_at) "
        "VALUES (?, ?, ?, ?, datetime('now', ?))"
    )
    await db.prepare(sql).bind(
        hash_token(token), user_id, hash_token(token + code), purpose, CODE_LENGTH
    ).run()
    return token, code


async def _waiting_user(db, token_hash: str, purpose: str) -> int | None:
    sql = "SELECT user_id FROM login_codes WHERE " + OPEN_CHECK
    return (
        await db.prepare(sql)
        .bind(token_hash, purpose, MAX_ATTEMPTS)
        .first("user_id")
    )


async def _count_attempt(db, token_hash: str) -> None:
    sql = "UPDATE login_codes SET attempts = attempts + 1 WHERE token_hash = ?"
    await db.prepare(sql).bind(token_hash).run()


async def _close(db, token_hash: str) -> None:
    sql = "DELETE FROM login_codes WHERE token_hash = ?"
    await db.prepare(sql).bind(token_hash).run()


async def finish_login_check(
    db, token: str, code: str, purpose: str = "login"
) -> int | None:
    token_hash = hash_token(token)
    sql = "SELECT code_hash FROM login_codes WHERE " + OPEN_CHECK
    stored = (
        await db.prepare(sql)
        .bind(token_hash, purpose, MAX_ATTEMPTS)
        .first("code_hash")
    )
    if stored is None:
        return None
    if not hmac.compare_digest(stored, hash_token(token + code)):
        await _count_attempt(db, token_hash)
        return None
    user_id = await _waiting_user(db, token_hash, purpose)
    await _close(db, token_hash)
    return user_id


async def finish_with_backup_code(db, token: str, code: str) -> int | None:
    token_hash = hash_token(token)
    user_id = await _waiting_user(db, token_hash, "login")
    if user_id is None:
        return None
    if not await use_backup_code(db, user_id, code):
        await _count_attempt(db, token_hash)
        return None
    await _close(db, token_hash)
    return user_id


async def trust_device(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    sql = (
        "INSERT INTO trusted_devices (token_hash, user_id, expires_at) "
        "VALUES (?, ?, datetime('now', ?))"
    )
    await db.prepare(sql).bind(hash_token(token), user_id, TRUST_LENGTH).run()
    return token


async def is_trusted(db, token: str, user_id: int) -> bool:
    sql = (
        "SELECT user_id FROM trusted_devices "
        "WHERE token_hash = ? AND expires_at > datetime('now')"
    )
    return await db.prepare(sql).bind(hash_token(token)).first("user_id") == user_id


async def forget_devices(db, user_id: int) -> None:
    sql = "DELETE FROM trusted_devices WHERE user_id = ?"
    await db.prepare(sql).bind(user_id).run()