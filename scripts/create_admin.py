import getpass
import re
import sys

from passwords import hash_password, is_strong

EMAIL = re.compile(r"[^@\s']+@[^@\s']+\.[^@\s']+")


def main() -> None:
    email = input("Admin email: ").strip()
    if not EMAIL.fullmatch(email):
        sys.exit("This does not look like an email address.")

    password = getpass.getpass("Password: ")
    if not is_strong(password):
        sys.exit(
            "Use 10-128 characters with a lowercase letter, an uppercase letter, "
            "a digit and a symbol, and no spaces."
        )
    if getpass.getpass("Password again: ") != password:
        sys.exit("The passwords do not match.")

    print()
    print("Run this in the D1 console:")
    print()
    print(
        "INSERT INTO users (email, password_hash, account_type) "
        f"VALUES ('{email}', '{hash_password(password)}', 'admin');"
    )


if __name__ == "__main__":
    main()