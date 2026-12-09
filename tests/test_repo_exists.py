from types import SimpleNamespace

import pytest

from repo import GitHubUnavailable, repo_exists


def fake_github(status):
    """A fake fetch that returns the given status instead of calling GitHub."""
    async def fetch(url, headers):
        return SimpleNamespace(status=status)
    return fetch


@pytest.mark.anyio
@pytest.mark.parametrize("status,expected", [(200, True), (401, False), (404, False)])
async def test_repo_exists(status, expected):
    assert await repo_exists("torvalds/linux", fake_github(status)) == expected


@pytest.mark.anyio
async def test_github_errors_are_raised():
    with pytest.raises(GitHubUnavailable):
        await repo_exists("torvalds/linux", fake_github(503))