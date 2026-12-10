import json

from codes import new_code


async def find_code(db, repo: str) -> str | None:
    owner, name = repo.split("/")
    sql = "SELECT code FROM links WHERE repo_owner = ? AND repo_name = ?"
    return await db.prepare(sql).bind(owner, name).first("code")


async def find_repo(db, code: str) -> str | None:
    sql = "SELECT repo_owner || '/' || repo_name AS repo FROM links WHERE code = ?"
    return await db.prepare(sql).bind(code.lower()).first("repo")

async def find_holder(db, code: str) -> str | None:
    sql = (
        "SELECT u.email AS email FROM links AS l "
        "JOIN users AS u ON u.id = l.holder_id WHERE l.code = ?"
    )
    return await db.prepare(sql).bind(code.lower()).first("email")

async def get_or_create_code(db, repo: str, user_id: int | None = None) -> str:
    if code := await find_code(db, repo):
        return code
    owner, name = repo.split("/")
    sql = (
        "INSERT INTO links (code, repo_owner, repo_name, creator_id, holder_id) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT DO NOTHING RETURNING code"
    )
    for _ in range(5):
        args = (new_code(), owner, name, user_id, user_id)
        code = await db.prepare(sql).bind(*args).first("code")
        if code:
            return code
        if code := await find_code(db, repo):
            return code
    raise RuntimeError("No free code after 5 tries")


async def add_link_with_code(db, code: str, repo: str, user_id: int) -> bool:
    owner, name = repo.split("/")
    sql = (
        "INSERT INTO links (code, repo_owner, repo_name, creator_id, holder_id) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING RETURNING code"
    )
    args = (code, owner, name, user_id, user_id)
    return await db.prepare(sql).bind(*args).first("code") == code


async def update_link(
    db, code: str, new_code: str, repo: str, holder_id: int | None
) -> None:
    owner, name = repo.split("/")
    sql = (
        "UPDATE links SET code = ?, repo_owner = ?, repo_name = ?, holder_id = ? "
        "WHERE code = ?"
    )
    await db.prepare(sql).bind(new_code, owner, name, holder_id, code).run()


async def delete_link(db, code: str) -> None:
    await db.prepare("DELETE FROM links WHERE code = ?").bind(code).run()


async def list_links(db, search: str = "") -> list[dict]:
    pattern = f"%{search.strip().lower()}%"
    sql = (
        "SELECT json_group_array(json_object("
        "'code', l.code, "
        "'repo', l.repo_owner || '/' || l.repo_name, "
        "'holder', h.email, "
        "'creator', c.email, "
        "'created_at', l.created_at)) AS rows "
        "FROM (SELECT * FROM links "
        "WHERE code LIKE ? OR lower(repo_owner || '/' || repo_name) LIKE ? "
        "ORDER BY created_at DESC, code LIMIT 200) AS l "
        "LEFT JOIN users AS h ON h.id = l.holder_id "
        "LEFT JOIN users AS c ON c.id = l.creator_id"
    )
    rows = await db.prepare(sql).bind(pattern, pattern).first("rows")
    return json.loads(rows)