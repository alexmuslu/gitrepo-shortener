from codes import new_code


async def find_code(db, repo: str) -> str | None:
    """The code of 'owner/name', if it already has one."""
    owner, name = repo.split("/")
    sql = "SELECT code FROM links WHERE repo_owner = ? AND repo_name = ?"
    return await db.prepare(sql).bind(owner, name).first("code")


async def find_repo(db, code: str) -> str | None:
    """The 'owner/name' a code points to, if the code exists."""
    sql = "SELECT repo_owner || '/' || repo_name AS repo FROM links WHERE code = ?"
    return await db.prepare(sql).bind(code.lower()).first("repo")


async def get_or_create_code(db, repo: str) -> str:
    """The repo's existing code, or a new one. A repo never gets two codes."""
    if code := await find_code(db, repo):
        return code
    owner, name = repo.split("/")
    sql = (
        "INSERT INTO links (code, repo_owner, repo_name) VALUES (?, ?, ?) "
        "ON CONFLICT DO NOTHING RETURNING code"
    )
    for _ in range(5):
        code = await db.prepare(sql).bind(new_code(), owner, name).first("code")
        if code:
            return code
        if code := await find_code(db, repo):
            return code
    raise RuntimeError("No free code after 5 tries")