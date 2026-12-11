import json
import re

from passwords import hash_password, verify_password

EMAIL = re.compile(r"[^@\s']+@[^@\s']+\.[^@\s']+")
ACCOUNT_TYPES = {"admin"}


def clean_email(email: str) -> str | None:
    email = email.strip()
    return email if EMAIL.fullmatch(email) and len(email) <= 254 else None


async def check_login(db, email: str, password: str) -> int | None:
    sql = "SELECT password_hash FROM users WHERE email = ?"
    stored = await db.prepare(sql).bind(email).first("password_hash")
    if stored is None or not verify_password(password, stored):
        return None
    sql = "SELECT id FROM users WHERE email = ?"
    return await db.prepare(sql).bind(email).first("id")


async def find_email(db, user_id: int) -> str | None:
    sql = "SELECT email FROM users WHERE id = ?"
    return await db.prepare(sql).bind(user_id).first("email")


async def find_user_id(db, email: str) -> int | None:
    sql = "SELECT id FROM users WHERE email = ?"
    return await db.prepare(sql).bind(email.strip()).first("id")

async def find_account_type(db, user_id: int) -> str | None:
    sql = "SELECT account_type FROM users WHERE id = ?"
    return await db.prepare(sql).bind(user_id).first("account_type")

async def is_active(db, user_id: int) -> bool:
    sql = "SELECT password_hash != '' AS active FROM users WHERE id = ?"
    return bool(await db.prepare(sql).bind(user_id).first("active"))


async def add_user(db, email: str, account_type: str) -> int:
    sql = (
        "INSERT INTO users (email, password_hash, account_type) "
        "VALUES (?, '', ?) RETURNING id"
    )
    return await db.prepare(sql).bind(email, account_type).first("id")


async def change_email(db, user_id: int, email: str) -> None:
    sql = "UPDATE users SET email = ? WHERE id = ?"
    await db.prepare(sql).bind(email, user_id).run()

async def set_password(db, user_id: int, password: str) -> None:
    sql = "UPDATE users SET password_hash = ? WHERE id = ?"
    await db.prepare(sql).bind(hash_password(password), user_id).run()

async def change_account_type(db, user_id: int, account_type: str) -> None:
    sql = "UPDATE users SET account_type = ? WHERE id = ?"
    await db.prepare(sql).bind(account_type, user_id).run()


async def count_active_admins(db) -> int:
    sql = (
        "SELECT count(*) AS n FROM users "
        "WHERE account_type = 'admin' AND password_hash != ''"
    )
    return await db.prepare(sql).first("n")


async def remove_user(db, user_id: int) -> None:
    await db.prepare("DELETE FROM users WHERE id = ?").bind(user_id).run()


async def list_users(db) -> list[dict]:
    sql = (
        "SELECT json_group_array(json_object("
        "'email', u.email, "
        "'account_type', u.account_type, "
        "'active', u.password_hash != '', "
        "'invite_expires_at', i.expires_at, "
        "'created_at', u.created_at)) AS rows "
        "FROM (SELECT * FROM users ORDER BY email) AS u "
        "LEFT JOIN invites AS i ON i.user_id = u.id"
    )
    rows = json.loads(await db.prepare(sql).first("rows"))
    for row in rows:
        row["active"] = bool(row["active"])
    return rows