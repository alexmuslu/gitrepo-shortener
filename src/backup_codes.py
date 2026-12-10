import secrets

from codes import DIGITS, LETTERS
from sessions import hash_token

ALPHABET = LETTERS + DIGITS
COUNT = 10


def new_backup_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(16))
    return "-".join(raw[i : i + 4] for i in range(0, 16, 4))


def clean(code: str) -> str:
    return code.strip().lower().replace("-", "").replace(" ", "")


async def replace_backup_codes(db, user_id: int) -> list[str]:
    await db.prepare("DELETE FROM backup_codes WHERE user_id = ?").bind(user_id).run()
    codes = [new_backup_code() for _ in range(COUNT)]
    sql = "INSERT INTO backup_codes (code_hash, user_id) VALUES (?, ?)"
    for code in codes:
        await db.prepare(sql).bind(hash_token(clean(code)), user_id).run()
    return codes


async def use_backup_code(db, user_id: int, code: str) -> bool:
    sql = "DELETE FROM backup_codes WHERE code_hash = ? AND user_id = ? RETURNING user_id"
    used = await db.prepare(sql).bind(hash_token(clean(code)), user_id).first("user_id")
    return used == user_id