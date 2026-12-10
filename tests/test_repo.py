import pytest

from repo import parse_repo


@pytest.mark.parametrize("text", [
    "https://github.com/torvalds/linux",
    "  https://github.com/torvalds/linux/  ",
    "https://github.com/torvalds/linux/tree/master",
    "https://github.com/torvalds/linux?tab=readme-ov-file",
    "https://github.com/torvalds/linux.git",
    "https://github.com/torvalds/linux/blob/master/README"
])
def test_accepts_github_links(text):
    assert parse_repo(text) == "torvalds/linux"


@pytest.mark.parametrize("text", [
    "https://github.com/torvalds/",
    "https://github.com/torvalds",
    "torvalds/linux",
    "http://github.com/torvalds/linux",
    "https://github.com.evil.com/torvalds/linux",
    "https://gitlab.com/torvalds/linux",
    "https://github.com/torvalds/li nux",
    "https://github.com/tor<script>/linux",
    ""
])
def test_rejects_everything_else(text):
    assert parse_repo(text) is None