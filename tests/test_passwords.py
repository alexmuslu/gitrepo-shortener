import pytest

from passwords import hash_password, is_strong, verify_password

GOOD = "k7#Vq9mZ!p"


@pytest.mark.parametrize(
    "password",
    [
        GOOD,
        GOOD + "a" * 118,
        "Ab1-" * 3,
    ],
)
def test_accepts_strong_passwords(password):
    assert is_strong(password)


@pytest.mark.parametrize(
    "password",
    [
        "",
        GOOD[:-1],
        GOOD + "a" * 119,
        GOOD.upper(),
        GOOD.lower(),
        "k#Vq!mZ!pR",
        "k7aVq9mZbp",
        "k7#Vq 9mZ!p",
        GOOD + "\n",
    ],
)
def test_rejects_weak_passwords(password):
    assert not is_strong(password)


def test_hash_format():
    algorithm, salt, digest = hash_password(GOOD).split("$")
    assert algorithm == "sha256"
    assert len(salt) == 32
    assert len(digest) == 64


def test_same_password_gets_a_different_hash():
    assert hash_password(GOOD) != hash_password(GOOD)


def test_verify_accepts_the_right_password():
    assert verify_password(GOOD, hash_password(GOOD))


def test_verify_rejects_a_wrong_password():
    assert not verify_password(GOOD + "x", hash_password(GOOD))


@pytest.mark.parametrize("stored", ["", "garbage", "md5$abc$def", "sha256$only-two"])
def test_verify_rejects_broken_hashes(stored):
    assert not verify_password(GOOD, stored)
