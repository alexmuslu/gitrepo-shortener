import pytest

from sessions import create_session, delete_session, find_session_user, hash_token

pytestmark = pytest.mark.anyio


@pytest.fixture
def user_id(db):
    cursor = db.conn.execute(
        "INSERT INTO users (email, password_hash, account_type) VALUES (?, ?, 'admin')",
        ("admin@example.com", "sha256$salt$hash"),
    )
    return cursor.lastrowid


async def test_new_session_finds_its_user(db, user_id):
    token = await create_session(db, user_id)
    assert await find_session_user(db, token) == user_id


async def test_only_the_hash_is_stored(db, user_id):
    token = await create_session(db, user_id)
    stored = db.conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert stored == hash_token(token)
    assert stored != token


async def test_unknown_token_finds_nobody(db, user_id):
    await create_session(db, user_id)
    assert await find_session_user(db, "not-a-real-token") is None


async def test_expired_session_finds_nobody(db, user_id):
    token = await create_session(db, user_id)
    db.conn.execute("UPDATE sessions SET expires_at = datetime('now', '-1 minute')")
    assert await find_session_user(db, token) is None


async def test_deleted_session_finds_nobody(db, user_id):
    token = await create_session(db, user_id)
    await delete_session(db, token)
    assert await find_session_user(db, token) is None