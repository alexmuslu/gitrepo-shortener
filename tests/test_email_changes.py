import re

from test_admin_users import (
    NEW,
    NEW_PASSWORD,
    accept,
    admin,
    invite,
    invite_token,
    second_admin,
    users,
)
from test_auth import EMAIL, client, login, mailer, send_code

MINE = "boss@new.example.com"
THEIRS = "jane@new.example.com"


def change(client, email, new_email):
    body = {"email": new_email, "account_type": "admin"}
    return client.put(f"/api/admin/users/{email}", json=body)


def confirm(client, code, old_code=""):
    body = {"code": code, "old_code": old_code}
    return client.post("/api/admin/users/email-code", json=body)


def code_for(mailer, address):
    text = [text for to, subject, text in mailer.sent if to == address][-1]
    return re.search(r"\d{6}", text).group()


def my_codes(mailer):
    return code_for(mailer, MINE), code_for(mailer, EMAIL)


def wrong_code(code):
    return "000000" if code != "000000" else "111111"


def test_both_my_addresses_get_a_code(admin, mailer):
    assert change(admin, EMAIL, MINE).json() == {
        "next": "code",
        "sent_to": MINE,
        "old_sent_to": EMAIL,
    }
    assert [to for to, subject, text in mailer.sent[-2:]] == [MINE, EMAIL]
    assert MINE in mailer.sent[-1][2]
    assert EMAIL in users(admin)


def test_my_email_changes_after_both_codes(admin, mailer):
    change(admin, EMAIL, MINE)
    assert confirm(admin, *my_codes(mailer)).json() == {"email": MINE}
    assert admin.get("/api/me").json() == {"email": MINE}
    assert EMAIL not in users(admin)


def test_other_admin_gets_the_code(admin, mailer):
    second_admin(admin, mailer)
    assert change(admin, NEW, THEIRS).json() == {"next": "code", "sent_to": NEW}
    to, subject, text = mailer.sent[-1]
    assert to == NEW
    assert EMAIL in text and THEIRS in text
    assert NEW in users(admin)


def test_other_admin_email_changes_after_their_code(admin, mailer):
    second_admin(admin, mailer)
    change(admin, NEW, THEIRS)
    assert confirm(admin, mailer.last_code()).status_code == 200
    assert THEIRS in users(admin)
    admin.cookies.clear()
    login(admin, THEIRS, NEW_PASSWORD)
    send_code(admin, mailer.last_code())
    assert admin.get("/api/me").json() == {"email": THEIRS}


def test_invited_user_email_changes_at_once(admin, mailer):
    invite(admin)
    token = invite_token(mailer)
    sent = len(mailer.sent)
    assert change(admin, NEW, THEIRS).json() == {"next": "done"}
    assert len(mailer.sent) == sent
    assert THEIRS in users(admin)
    assert accept(admin, token).status_code == 404


def test_new_address_code_alone_does_not_change(admin, mailer):
    change(admin, EMAIL, MINE)
    new_code, old_code = my_codes(mailer)
    assert confirm(admin, new_code).status_code == 401
    assert confirm(admin, new_code, wrong_code(old_code)).status_code == 401
    assert EMAIL in users(admin)


def test_old_address_code_alone_does_not_change(admin, mailer):
    change(admin, EMAIL, MINE)
    new_code, old_code = my_codes(mailer)
    assert confirm(admin, wrong_code(new_code), old_code).status_code == 401
    assert confirm(admin, old_code, new_code).status_code == 401
    assert EMAIL in users(admin)


def test_code_stops_working_after_five_wrong_tries(admin, mailer):
    change(admin, EMAIL, MINE)
    new_code, old_code = my_codes(mailer)
    for _ in range(5):
        confirm(admin, wrong_code(new_code), old_code)
    assert confirm(admin, new_code, old_code).status_code == 401


def test_code_needs_the_cookie(admin, mailer):
    change(admin, EMAIL, MINE)
    admin.cookies.delete("email_check")
    assert confirm(admin, *my_codes(mailer)).status_code == 401


def test_code_works_only_for_the_admin_who_asked(admin, mailer, db):
    second_admin(admin, mailer)
    change(admin, EMAIL, MINE)
    db.conn.execute(
        "UPDATE email_changes SET asked_by = (SELECT id FROM users WHERE email = ?)",
        (NEW,),
    )
    assert confirm(admin, *my_codes(mailer)).status_code == 401


def test_expired_code_is_refused(admin, mailer, db):
    change(admin, EMAIL, MINE)
    sql = "UPDATE email_changes SET expires_at = datetime('now', '-1 minute')"
    db.conn.execute(sql)
    assert confirm(admin, *my_codes(mailer)).status_code == 401


def test_email_taken_while_waiting(admin, mailer):
    change(admin, EMAIL, MINE)
    codes = my_codes(mailer)
    invite(admin, MINE)
    assert confirm(admin, *codes).status_code == 409
    assert EMAIL in users(admin)


def test_failed_email_changes_nothing(admin, mailer):
    mailer.broken = True
    assert change(admin, EMAIL, MINE).status_code == 502
    assert EMAIL in users(admin)


def test_deleting_the_user_cancels_the_change(admin, mailer, db):
    second_admin(admin, mailer)
    change(admin, NEW, THEIRS)
    db.conn.execute("DELETE FROM users WHERE email = ?", (NEW,))
    assert db.conn.execute("SELECT count(*) FROM email_changes").fetchone()[0] == 0


def test_change_is_recorded_after_the_code(admin, mailer):
    change(admin, EMAIL, MINE)
    activity = admin.get("/api/admin/activity").json()["activity"]
    actions = [entry["action"] for entry in activity]
    assert "Changed user email" not in actions
    confirm(admin, *my_codes(mailer))
    entry = admin.get("/api/admin/activity").json()["activity"][0]
    assert (entry["action"], entry["old"], entry["new"]) == (
        "Changed user email",
        EMAIL,
        MINE,
    )