import re

PREFIX = "https://github.com/"
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")


def parse_repo(text: str) -> str | None:
    """'https://github.com/torvalds/linux' -> 'torvalds/linux'. None if invalid."""
    text = text.strip()
    if not text.startswith(PREFIX):
        return None
    text = text.removeprefix(PREFIX)
    text = text.split("?")[0].split("#")[0]
    parts = text.split("/")
    if len(parts) < 2:
        return None
    owner = parts[0]
    name = parts[1].removesuffix(".git")
    if not OWNER.fullmatch(owner) or not NAME.fullmatch(name):
        return None
    return f"{owner}/{name}"


class GitHubUnavailable(Exception):
    """GitHub did not answer or gave an unexpected answer."""


async def repo_exists(repo: str, fetch) -> bool:
    """Is 'torvalds/linux' a public GitHub repository?"""
    url = f"https://github.com/{repo}.git/info/refs?service=git-upload-pack"
    response = await fetch(url, headers={"User-Agent": "gitrepo.co.nz"})
    if response.status == 200:
        return True
    if response.status in (401, 404):
        return False
    raise GitHubUnavailable(f"GitHub answered {response.status}")