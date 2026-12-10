import hashlib
import hmac
import re
import secrets

ALGORITHM = "sha256"

STRONG_PASSWORD = re.compile(
    r"(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9\s])\S{10,128}"
)


def is_strong(password: str) -> bool:
    return STRONG_PASSWORD.fullmatch(password) is not None


def _digest(salt: str, password: str) -> str:
    return hashlib.sha256((salt + password).encode()).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    return f"{ALGORITHM}${salt}${_digest(salt, password)}"


def verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != ALGORITHM:
        return False
    _, salt, digest = parts
    return hmac.compare_digest(_digest(salt, password), digest)