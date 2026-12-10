import re

import pytest

from main import app, get_fetch
from test_api import fake_fetch
from test_auth import EMAIL, client, login, mailer, send_code, sign_in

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


def test_users_need_a_session(client):
    assert client.get("/api/admin/users").status_code == 401
    assert invite(client).status_code == 401
    body = {"email": NEW}
    assert client.put(f"/api/admin/users/{EMAIL}", json=body).status_code == 401
    assert client.delete(f"/api/admin/users/{EMAIL}").status_code == 401


def test_invite_sends_an_email(admin, mailer):
    assert invite(admin).json() == {"email": NEW, "email_sent": True}
    to, subject, text = mailer.sent[-1]
    assert to == NEW
    assert "/admin/invite/#token=" in text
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
    assert admin.get("/api/me").json() == {"email": NEW}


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
    assert admin.put(f"/api/admin/users/{NEW}", json=body).status_code == 204
    assert "jane@new.example.com" in users(admin)


def test_email_cannot_be_taken_twice(admin):
    invite(admin)
    body = {"email": EMAIL, "account_type": "admin"}
    assert admin.put(f"/api/admin/users/{NEW}", json=body).status_code == 409


def test_delete_a_user_and_keep_their_links(admin):
    invite(admin)
    code = admin.post("/api/admin/links", json={"url": LINUX}).json()["code"]
    body = {"code": code, "url": LINUX, "holder": NEW}
    admin.put(f"/api/admin/links/{code}", json=body)
    assert admin.delete(f"/api/admin/users/{NEW}").status_code == 204
    assert NEW not in users(admin)
    link = admin.get("/api/admin/links").json()["links"][0]
    assert link["holder"] is None
    assert admin.get(f"/{code}", follow_redirects=False).status_code == 302


def test_admin_cannot_delete_themself(admin):
    response = admin.delete(f"/api/admin/users/{EMAIL}")
    assert response.status_code == 400
    assert EMAIL in users(admin)


def test_missing_user_is_reported(admin):
    assert admin.delete("/api/admin/users/nobody@example.com").status_code == 404