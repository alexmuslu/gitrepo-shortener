import pytest

import links
from links import find_repo, get_or_create_code

pytestmark = pytest.mark.anyio


async def test_new_repo_gets_a_code(db):
    code = await get_or_create_code(db, "torvalds/linux")
    assert await find_repo(db, code) == "torvalds/linux"


async def test_same_repo_gets_same_code(db):
    first = await get_or_create_code(db, "torvalds/linux")
    second = await get_or_create_code(db, "Torvalds/Linux")
    assert first == second


async def test_codes_work_in_capitals(db):
    code = await get_or_create_code(db, "torvalds/linux")
    assert await find_repo(db, code.upper()) == "torvalds/linux"


async def test_unknown_code(db):
    assert await find_repo(db, "zzzzz9") is None


async def test_taken_code_is_skipped(db, monkeypatch):
    codes = iter(["aaaaa2", "aaaaa2", "bbbbb3"])
    monkeypatch.setattr(links, "new_code", lambda: next(codes))
    assert await get_or_create_code(db, "torvalds/linux") == "aaaaa2"
    assert await get_or_create_code(db, "python/cpython") == "bbbbb3"