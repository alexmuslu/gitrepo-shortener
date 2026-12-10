import pytest
from fastapi.testclient import TestClient

from main import app, get_db
from passwords import hash_password

EMAIL = "admin@example.com"
PASSWORD = "k7#Vq9mZ!p"


@pytest.fixture
def client(db):
    db.conn.execute(
        "INSERT INTO users (email, password_hash, account_type) VALUES (?, ?, 'admin')",
        (EMAIL, hash_password(PASSWORD)),
    )
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/login", json={"email": email, "password": password})


def test_login_sets_a_safe_cookie(client):
    response = login(client)
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie


def test_signed_in_user_is_known(client):
    login(client)
    assert client.get("/api/me").json() == {"user_id": 1}


def test_email_is_not_case_sensitive(client):
    assert login(client, email="Admin@Example.com").status_code == 204


@pytest.mark.parametrize(
    "email, password",
    [
        (EMAIL, PASSWORD + "x"),
        ("someone@example.com", PASSWORD),
        ("' OR '1'='1", "' OR '1'='1"),
        (EMAIL + "' --", "anything"),
    ],
)
def test_wrong_login_is_refused(client, email, password):
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong email or password"}
    assert "set-cookie" not in response.headers


def test_me_needs_a_session(client):
    assert client.get("/api/me").status_code == 401


def test_fake_cookie_is_refused(client):
    client.cookies.set("session", "made-up-token")
    assert client.get("/api/me").status_code == 401


def test_logout_ends_the_session(client):
    login(client)
    token = client.cookies.get("session")
    assert client.post("/api/logout").status_code == 204
    client.cookies.set("session", token)
    assert client.get("/api/me").status_code == 401