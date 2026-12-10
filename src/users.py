import json

from passwords import verify_password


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


async def list_users(db) -> list[dict]:
    sql = (
        "SELECT json_group_array(json_object('email', email)) AS rows "
        "FROM (SELECT email FROM users ORDER BY email)"
    )
    return json.loads(await db.prepare(sql).first("rows"))