import secrets

LETTERS = "abcdefghjkmnpqrstuvwxyz"
DIGITS = "23456789"


def new_code() -> str:
    """Six random characters with at least one letter and one digit."""
    while True:
        code = "".join(secrets.choice(LETTERS + DIGITS) for c in range(6))
        has_letter = any(c in LETTERS for c in code)
        has_digit = any(c in DIGITS for c in code)
        if has_letter and has_digit:
            return code