import re

import pytest

from main import app, get_fetch
from test_api import fake_fetch
from test_auth import EMAIL, PASSWORD, client, login, mailer, send_code, sign_in

NEW = "jane@example.com"
NEW_PASSWORD = "Qw3!zXc9#vBn"
LINUX = "https://github.com/torvalds/linux"


@pytest.fixture
def admin(client, mailer):
    app.dependency_overrides[get_fetch] = lambda: fake_fetch
    sign_in(client, mailer)
    return client


def users(client):
    listed = client.get("/api/admin/users").json()["users"]
    return {user["email"]: user for user in listed}


def invite(client, email=NEW, account_type="admin"):
    body = {"email": email, "account_type": account_type}
    return client.post("/api/admin/users", json=body)


def invite_token(mailer):
    return re.search(r"#token=(\S+)", mailer.sent[-1][2]).group(1)


def accept(client, token, password=NEW_PASSWORD):
    return client.post("/api/invite/accept", json={"token": token, "password": password})


def ask_delete_code(client, password):
    return client.post("/api/me/delete-code", json={"password": password})


def delete_me(client, code):
    return client.request("DELETE", "/api/me", json={"code": code})


def second_admin(admin, mailer):
    invite(admin)
    accept(admin, invite_token(mailer))


def test_users_need_a_session(client):
    assert client.get("/api/admin/users").status_code == 401
    assert invite(client).status_code == 401
    body = {"email": NEW}
    assert client.put(f"/api/admin/users/{EMAIL}", json=body).status_code == 401


def test_invite_sends_an_email(admin, mailer):
    assert invite(admin).json() == {"email": NEW, "email_sent": True}
    to, subject, text = mailer.sent[-1]
    assert to == NEW
    assert "/dashboard/invite/#token=" in text
    user = users(admin)[NEW]
    assert user["active"] is False
    assert user["invite_expires_at"]


def test_invited_user_cannot_sign_in_yet(admin):
    invite(admin)
    admin.post("/api/logout")
    assert login(admin, NEW, "").status_code == 401


def test_invite_page_shows_the_email(admin, mailer):
    invite(admin)
    response = admin.post("/api/invite/check", json={"token": invite_token(mailer)})
    assert response.json() == {"email": NEW}


def test_accepted_invite_can_sign_in(admin, mailer):
    invite(admin)
    assert accept(admin, invite_token(mailer)).status_code == 204
    assert users(admin)[NEW]["active"] is True
    admin.post("/api/logout")
    admin.cookies.clear()
    assert login(admin, NEW, NEW_PASSWORD).json() == {"next": "code"}
    assert send_code(admin, mailer.last_code()).status_code == 204
    assert admin.get("/api/me").json()["email"] == NEW


def test_invite_works_once(admin, mailer):
    invite(admin)
    token = invite_token(mailer)
    accept(admin, token)
    assert accept(admin, token).status_code == 404


def test_weak_password_is_refused(admin, mailer):
    invite(admin)
    assert accept(admin, invite_token(mailer), "short").status_code == 400
    assert users(admin)[NEW]["active"] is False


def test_expired_invite_is_refused(admin, mailer, db):
    invite(admin)
    db.conn.execute("UPDATE invites SET expires_at = datetime('now', '-1 minute')")
    token = invite_token(mailer)
    assert admin.post("/api/invite/check", json={"token": token}).status_code == 404
    assert accept(admin, token).status_code == 404


def test_fake_invite_is_refused(client):
    assert client.post("/api/invite/check", json={"token": "made-up"}).status_code == 404


def test_resend_replaces_the_old_link(admin, mailer):
    invite(admin)
    old = invite_token(mailer)
    assert admin.post(f"/api/admin/users/{NEW}/invite").json()["email_sent"] is True
    assert accept(admin, old).status_code == 404
    assert accept(admin, invite_token(mailer)).status_code == 204


def test_active_user_gets_no_new_invite(admin):
    assert admin.post(f"/api/admin/users/{EMAIL}/invite").status_code == 400


def test_failed_invite_email_is_reported(admin, mailer):
    mailer.broken = True
    assert invite(admin).json() == {"email": NEW, "email_sent": False}


@pytest.mark.parametrize(
    "email, account_type, status",
    [
        ("not-an-email", "admin", 400),
        ("x'@example.com", "admin", 400),
        (NEW, "classic", 400),
        (EMAIL.upper(), "admin", 409),
    ],
)
def test_bad_invites_are_refused(admin, email, account_type, status):
    assert invite(admin, email, account_type).status_code == status


def test_change_a_users_email(admin):
    invite(admin)
    body = {"email": "jane@new.example.com", "account_type": "admin"}
    assert admin.put(f"/api/admin/users/{NEW}", json=body).json() == {"next": "done"}
    assert "jane@new.example.com" in users(admin)


def test_email_cannot_be_taken_twice(admin):
    invite(admin)
    body = {"email": EMAIL, "account_type": "admin"}
    assert admin.put(f"/api/admin/users/{NEW}", json=body).status_code == 409


def test_users_cannot_be_deleted_from_the_panel(admin):
    invite(admin)
    assert admin.delete(f"/api/admin/users/{NEW}").status_code == 405
    assert NEW in users(admin)


def test_deleting_in_the_database_cleans_up(admin, mailer, db):
    second_admin(admin, mailer)
    code = admin.post("/api/admin/links", json={"url": LINUX}).json()["code"]
    body = {"code": code, "url": LINUX, "holder": NEW}
    admin.put(f"/api/admin/links/{code}", json=body)
    db.conn.execute("DELETE FROM users WHERE email = ?", (NEW,))
    assert NEW not in users(admin)
    link = admin.get("/api/admin/links").json()["links"][0]
    assert link["holder"] is None
    assert link["creator"] == EMAIL
    assert admin.get(f"/{code}", follow_redirects=False).status_code == 302


def test_deleting_a_signed_in_user_ends_their_session(client, mailer, db):
    sign_in(client, mailer, trust_device=True)
    db.conn.execute("DELETE FROM users WHERE email = ?", (EMAIL,))
    assert client.get("/api/me").status_code == 401
    for table in ["sessions", "trusted_devices", "login_codes"]:
        assert db.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_deleting_my_account_needs_a_session(client):
    assert ask_delete_code(client, PASSWORD).status_code == 401
    assert delete_me(client, "123456").status_code == 401


def test_last_admin_cannot_delete_their_account(admin, mailer):
    sent = len(mailer.sent)
    assert ask_delete_code(admin, PASSWORD).status_code == 400
    assert len(mailer.sent) == sent
    assert EMAIL in users(admin)


def test_wrong_password_sends_no_code(admin, mailer):
    second_admin(admin, mailer)
    sent = len(mailer.sent)
    assert ask_delete_code(admin, "Wrong-pass-1!").status_code == 401
    assert len(mailer.sent) == sent


def test_password_alone_does_not_delete(admin, mailer):
    second_admin(admin, mailer)
    assert ask_delete_code(admin, PASSWORD).json() == {"email": EMAIL}
    wrong = "000000" if mailer.last_code() != "000000" else "111111"
    assert delete_me(admin, wrong).status_code == 401
    assert EMAIL in users(admin)


def test_code_without_the_cookie_does_not_delete(admin, mailer):
    second_admin(admin, mailer)
    ask_delete_code(admin, PASSWORD)
    admin.cookies.delete("delete_check")
    assert delete_me(admin, mailer.last_code()).status_code == 401
    assert EMAIL in users(admin)


def test_user_deletes_their_own_account(admin, mailer):
    second_admin(admin, mailer)
    code = admin.post("/api/admin/links", json={"url": LINUX}).json()["code"]
    ask_delete_code(admin, PASSWORD)
    to, subject, text = mailer.sent[-1]
    assert to == EMAIL
    assert "deletion" in subject
    assert delete_me(admin, mailer.last_code()).status_code == 204
    assert admin.get("/api/me").status_code == 401
    admin.cookies.clear()
    login(admin, NEW, NEW_PASSWORD)
    send_code(admin, mailer.last_code())
    assert EMAIL not in users(admin)
    assert admin.get("/api/admin/links").json()["links"][0]["creator"] is None
    assert admin.get(f"/{code}", follow_redirects=False).status_code == 302