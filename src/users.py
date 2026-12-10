from passwords import verify_password


async def check_login(db, email: str, password: str) -> int | None:
    sql = "SELECT password_hash FROM users WHERE email = ?"
    stored = await db.prepare(sql).bind(email).first("password_hash")
    if stored is None or not verify_password(password, stored):
        return None
    sql = "SELECT id FROM users WHERE email = ?"
    return await db.prepare(sql).bind(email).first("id")