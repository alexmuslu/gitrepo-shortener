import re

PREFIX = "https://github.com/"
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")


def parse_repo(text: str) -> str | None:
    """'https://github.com/torvalds/linux' -> 'torvalds/linux'. Geçersizse None."""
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