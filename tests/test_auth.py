import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from mail import EmailFailed
from main import app, get_db, get_login_limiter, get_mailer
from passwords import hash_password

EMAIL = "admin@example.com"
PASSWORD = "k7#Vq9mZ!p"

class FakeLimiter:
    def __init__(self, allowed=1000):
        self.allowed = allowed
        self.calls = 0

    async def limit(self, options):
        self.calls += 1
        return SimpleNamespace(success=self.calls <= self.allowed)

class FakeMailer:
    def __init__(self):
        self.sent = []
        self.broken = False

    async def __call__(self, to, subject, text):
        if self.broken:
            raise EmailFailed("Resend answered 500")
        self.sent.append((to, subject, text))

    def last_code(self):
        return re.search(r"\d{6}", self.sent[-1][2]).group()


@pytest.fixture
def mailer():
    return FakeMailer()


@pytest.fixture
def client(db, mailer):
    db.conn.execute(
        "INSERT INTO users (email, password_hash, account_type) VALUES (?, ?, 'admin')",
        (EMAIL, hash_password(PASSWORD)),
    )
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_mailer] = lambda: mailer
    app.dependency_overrides[get_login_limiter] = lambda: FakeLimiter()
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/login", json={"email": email, "password": password})


def send_code(client, code, trust_device=False):
    return client.post("/api/login/code", json={"code": code, "trust_device": trust_device})


def sign_in(client, mailer, trust_device=False):
    login(client)
    return send_code(client, mailer.last_code(), trust_device)


def test_password_alone_only_sends_a_code(client, mailer):
    response = login(client)
    assert response.json() == {"next": "code"}
    assert mailer.sent[-1][0] == EMAIL
    assert client.get("/api/me").status_code == 401


def test_right_code_signs_in(client, mailer):
    assert sign_in(client, mailer).status_code == 204
    assert client.get("/api/me").json()["email"] == EMAIL


def test_session_cookie_is_safe(client, mailer):
    cookie = sign_in(client, mailer).headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie


def test_email_is_not_case_sensitive(client):
    assert login(client, email="Admin@Example.com").json() == {"next": "code"}


@pytest.mark.parametrize(
    "email, password",
    [
        (EMAIL, PASSWORD + "x"),
        ("someone@example.com", PASSWORD),
        ("' OR '1'='1", "' OR '1'='1"),
        (EMAIL + "' --", "anything"),
    ],
)
def test_wrong_login_is_refused(client, mailer, email, password):
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong email or password"}
    assert "set-cookie" not in response.headers
    assert mailer.sent == []


def test_wrong_code_is_refused(client, mailer):
    login(client)
    wrong = "000000" if mailer.last_code() != "000000" else "111111"
    assert send_code(client, wrong).status_code == 401
    assert client.get("/api/me").status_code == 401


def test_code_stops_working_after_five_wrong_tries(client, mailer):
    login(client)
    right = mailer.last_code()
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        send_code(client, wrong)
    assert send_code(client, right).status_code == 401


def test_expired_code_is_refused(client, mailer, db):
    login(client)
    db.conn.execute("UPDATE login_codes SET expires_at = datetime('now', '-1 minute')")
    assert send_code(client, mailer.last_code()).status_code == 401


def test_code_works_only_once(client, mailer):
    sign_in(client, mailer)
    assert send_code(client, mailer.last_code()).status_code == 401


def test_code_needs_the_login_cookie(client, mailer):
    login(client)
    code = mailer.last_code()
    client.cookies.clear()
    assert send_code(client, code).status_code == 401


def test_failed_email_asks_for_a_backup_code(client, mailer):
    mailer.broken = True
    assert login(client).json() == {"next": "backup_code"}


def test_trusted_device_skips_the_code(client, mailer):
    sign_in(client, mailer, trust_device=True)
    sent = len(mailer.sent)
    client.post("/api/logout")
    assert login(client).json() == {"next": "done"}
    assert len(mailer.sent) == sent
    assert client.get("/api/me").json()["email"] == EMAIL


def test_untrusted_device_still_needs_the_code(client, mailer):
    sign_in(client, mailer)
    client.post("/api/logout")
    assert login(client).json() == {"next": "code"}


def test_trusted_device_still_needs_the_password(client, mailer):
    sign_in(client, mailer, trust_device=True)
    assert login(client, password=PASSWORD + "x").status_code == 401


def test_expired_trust_needs_the_code(client, mailer, db):
    sign_in(client, mailer, trust_device=True)
    db.conn.execute("UPDATE trusted_devices SET expires_at = datetime('now', '-1 minute')")
    assert login(client).json() == {"next": "code"}

def test_me_shows_the_account_type(client, mailer):
    sign_in(client, mailer)
    assert client.get("/api/me").json() == {"email": EMAIL, "account_type": "admin"}

def test_me_needs_a_session(client):
    assert client.get("/api/me").status_code == 401


def test_fake_cookie_is_refused(client):
    client.cookies.set("session", "made-up-token")
    assert client.get("/api/me").status_code == 401


def test_logout_ends_the_session(client, mailer):
    sign_in(client, mailer)
    token = client.cookies.get("session")
    assert client.post("/api/logout").status_code == 204
    client.cookies.set("session", token)
    assert client.get("/api/me").status_code == 401


def test_forgetting_devices_needs_a_session(client):
    assert client.post("/api/trusted-devices/forget").status_code == 401


def test_forgotten_device_needs_the_code_again(client, mailer):
    sign_in(client, mailer, trust_device=True)
    trusted = client.cookies.get("trusted_device")
    assert client.post("/api/trusted-devices/forget").status_code == 204
    client.post("/api/logout")
    client.cookies.set("trusted_device", trusted)
    assert login(client).json() == {"next": "code"}


def test_too_many_sign_in_attempts_are_refused(client):
    limiter = FakeLimiter(allowed=5)
    app.dependency_overrides[get_login_limiter] = lambda: limiter
    statuses = [login(client, password="wrong").status_code for _ in range(6)]
    assert statuses == [401] * 5 + [429]
    assert login(client).status_code == 429