import re
import secrets

LETTERS = "abcdefghjkmnpqrstuvwxyz"
DIGITS = "23456789"

CUSTOM_CODE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,8}[a-z0-9])?")
RESERVED = {
    "admin", "api", "health", "login", "logout", "docs", "redoc", "openapi",
    "static", "assets", "robots", "sitemap", "favicon", "security", "well-known",
    "github", "gitrepo", "support", "help", "www", "dashboard", "invite", "reset", "check", "panel",
}


def new_code() -> str:
    while True:
        code = "".join(secrets.choice(LETTERS + DIGITS) for _ in range(6))
        has_letter = any(c in LETTERS for c in code)
        has_digit = any(c in DIGITS for c in code)
        if has_letter and has_digit:
            return code


def clean_custom_code(code: str) -> str | None:
    code = code.strip().lower()
    if not CUSTOM_CODE.fullmatch(code) or code in RESERVED:
        return None
    return code