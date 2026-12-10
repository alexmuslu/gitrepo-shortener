import re

from codes import new_code

CODE = re.compile(r"(?=.*[a-z])(?=.*[2-9])[a-hj-km-np-z2-9]{6}")


def test_codes_follow_the_rules():
    for _ in range(1000):
        assert CODE.fullmatch(new_code())


def test_codes_are_different():
    codes = {new_code() for _ in range(1000)}
    assert len(codes) > 990