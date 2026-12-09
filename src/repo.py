PREFIX = "https://github.com/"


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
    if not owner or not name:
        return None
    return f"{owner}/{name}"