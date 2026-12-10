import pytest

from backup_codes import COUNT, clean
from test_auth import EMAIL, client, login, mailer, sign_in


def backup(client, code, trust_device=False):
    return client.post(
        "/api/login/backup-code", json={"code": code, "trust_device": trust_device}
    )


@pytest.fixture
def codes(client, mailer):
    sign_in(client, mailer)
    codes = client.post("/api/backup-codes").json()["codes"]
    client.post("/api/logout")
    return codes


def test_making_codes_needs_a_session(client):
    assert client.post("/api/backup-codes").status_code == 401


def test_ten_different_codes(codes):
    assert len(set(codes)) == COUNT
    assert all(len(code) == 19 and code.count("-") == 3 for code in codes)


def test_backup_code_signs_in(client, codes):
    login(client)
    assert backup(client, codes[0]).status_code == 204
    assert client.get("/api/me").json() == {"email": EMAIL}


def test_backup_code_works_once(client, codes):
    login(client)
    backup(client, codes[0])
    client.post("/api/logout")
    login(client)
    assert backup(client, codes[0]).status_code == 401


def test_backup_code_ignores_case_and_dashes(client, codes):
    login(client)
    assert backup(client, clean(codes[1]).upper()).status_code == 204


def test_new_codes_replace_old_ones(client, mailer, codes):
    sign_in(client, mailer)
    client.post("/api/backup-codes")
    client.post("/api/logout")
    login(client)
    assert backup(client, codes[0]).status_code == 401


def test_backup_code_needs_the_password_first(client, codes):
    assert backup(client, codes[0]).status_code == 401


def test_backup_code_works_when_email_fails(client, mailer, codes):
    mailer.broken = True
    assert login(client).json() == {"next": "backup_code"}
    assert backup(client, codes[0]).status_code == 204


def test_wrong_backup_codes_count_as_tries(client, codes):
    login(client)
    for _ in range(5):
        backup(client, "aaaa-aaaa-aaaa-aaaa")
    assert backup(client, codes[0]).status_code == 401