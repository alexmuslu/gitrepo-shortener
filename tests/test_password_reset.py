import pytest

from test_admin_users import admin, invite
from test_auth import EMAIL, PASSWORD, client, login, mailer, send_code, sign_in

NEW_PASSWORD = "Zx8#mQ2!vLp4"


def ask_code(client, email=EMAIL):
    return client.post("/api/password/reset-code", json={"email": email})


def reset(client, code, password=NEW_PASSWORD):
    return client.post("/api/password/reset", json={"code": code, "password": password})


def wrong_code(mailer):
    return "000000" if mailer.last_code() != "000000" else "111111"


def can_log_in(client, mailer, password):
    client.cookies.clear()
    if login(client, password=password).status_code != 200:
        return False
    return send_code(client, mailer.last_code()).status_code == 204


def test_code_goes_to_the_account_email(client, mailer):
    assert ask_code(client).json() == {"next": "code"}
    to, subject, text = mailer.sent[-1]
    assert to == EMAIL
    assert "reset" in subject
    assert client.cookies.get("reset_check")


def test_email_is_not_case_sensitive(client, mailer):
    ask_code(client, EMAIL.upper())
    assert mailer.sent[-1][0] == EMAIL


@pytest.mark.parametrize("email", ["nobody@example.com", "not an email", ""])
def test_unknown_email_gets_the_same_answer(client, mailer, email):
    response = ask_code(client, email)
    assert response.status_code == 200
    assert response.json() == {"next": "code"}
    assert response.cookies.get("reset_check")
    assert mailer.sent == []


def test_invited_user_gets_no_code(admin, mailer):
    invite(admin)
    sent = len(mailer.sent)
    ask_code(admin, "jane@example.com")
    assert len(mailer.sent) == sent


def test_right_code_sets_the_new_password(client, mailer):
    ask_code(client)
    assert reset(client, mailer.last_code()).status_code == 204
    assert can_log_in(client, mailer, NEW_PASSWORD)
    assert not can_log_in(client, mailer, PASSWORD)


def test_reset_logs_out_everywhere(client, mailer):
    sign_in(client, mailer)
    assert client.get("/api/me").status_code == 200
    ask_code(client)
    reset(client, mailer.last_code())
    assert client.get("/api/me").status_code == 401


def test_wrong_code_keeps_the_old_password(client, mailer):
    ask_code(client)
    assert reset(client, wrong_code(mailer)).status_code == 401
    assert can_log_in(client, mailer, PASSWORD)


def test_weak_password_is_refused_and_the_code_still_works(client, mailer):
    ask_code(client)
    code = mailer.last_code()
    assert reset(client, code, "short").status_code == 400
    assert reset(client, code).status_code == 204


def test_code_stops_working_after_five_wrong_tries(client, mailer):
    ask_code(client)
    code = mailer.last_code()
    for _ in range(5):
        reset(client, wrong_code(mailer))
    assert reset(client, code).status_code == 401


def test_code_works_only_once(client, mailer):
    ask_code(client)
    code = mailer.last_code()
    reset(client, code)
    assert reset(client, code, "An0ther!Pass").status_code == 401


def test_code_needs_the_cookie(client, mailer):
    ask_code(client)
    client.cookies.delete("reset_check")
    assert reset(client, mailer.last_code()).status_code == 401


def test_expired_code_is_refused(client, mailer, db):
    ask_code(client)
    db.conn.execute("UPDATE login_codes SET expires_at = datetime('now', '-1 minute')")
    assert reset(client, mailer.last_code()).status_code == 401


def test_reset_code_cannot_log_in(client, mailer):
    ask_code(client)
    client.cookies.set("login_check", client.cookies.get("reset_check"))
    assert send_code(client, mailer.last_code()).status_code == 401


def test_login_code_cannot_reset_the_password(client, mailer):
    login(client)
    client.cookies.set("reset_check", client.cookies.get("login_check"))
    assert reset(client, mailer.last_code()).status_code == 401
    assert can_log_in(client, mailer, PASSWORD)


def test_failed_email_is_reported(client, mailer):
    mailer.broken = True
    assert ask_code(client).status_code == 502


def test_reset_is_recorded(admin, mailer):
    ask_code(admin)
    reset(admin, mailer.last_code())
    assert can_log_in(admin, mailer, NEW_PASSWORD)
    entry = admin.get("/api/admin/activity").json()["activity"][0]
    assert (entry["actor"], entry["action"]) == (EMAIL, "Reset password")