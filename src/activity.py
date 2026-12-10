import json


async def record(
    db,
    user_id: int,
    action: str,
    target: str,
    old: str | None = None,
    new: str | None = None,
) -> None:
    sql = (
        "INSERT INTO activity (actor, action, target, old_value, new_value) "
        "SELECT email, ?, ?, ?, ? FROM users WHERE id = ?"
    )
    await db.prepare(sql).bind(action, target, old, new, user_id).run()


async def list_activity(db) -> list[dict]:
    sql = (
        "SELECT json_group_array(json_object("
        "'created_at', created_at, "
        "'actor', actor, "
        "'action', action, "
        "'target', target, "
        "'old', old_value, "
        "'new', new_value)) AS rows "
        "FROM (SELECT * FROM activity ORDER BY id DESC LIMIT 200)"
    )
    return json.loads(await db.prepare(sql).first("rows"))