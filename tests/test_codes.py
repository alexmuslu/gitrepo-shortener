import re

import pytest

from codes import clean_custom_code, new_code

CODE = re.compile(r"(?=.*[a-z])(?=.*[2-9])[a-hj-km-np-z2-9]{6}")


def test_codes_follow_the_rules():
    for _ in range(1000):
        assert CODE.fullmatch(new_code())


def test_codes_are_different():
    codes = {new_code() for _ in range(1000)}
    assert len(codes) > 990


@pytest.mark.parametrize(
    "code, cleaned",
    [
        ("linux", "linux"),
        ("Linux", "linux"),
        (" fastapi ", "fastapi"),
        ("a", "a"),
        ("torvalds-1", "torvalds-1"),
        ("abcdefghij", "abcdefghij"),
    ],
)
def test_good_custom_codes(code, cleaned):
    assert clean_custom_code(code) == cleaned


@pytest.mark.parametrize(
    "code",
    [
        "",
        "abcdefghijk",
        "-linux",
        "linux-",
        "li nux",
        "li_nux",
        "lin.ux",
        "çay",
        "admin",
        "API",
        "www",
        "dashboard",
    ],
)
def test_bad_custom_codes(code):
    assert clean_custom_code(code) is None