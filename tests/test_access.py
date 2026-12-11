import pytest
from fastapi.routing import APIRoute

from main import app
from test_auth import client, login, mailer, send_code

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/{code}"),
    ("POST", "/api/links"),
    ("POST", "/api/login"),
    ("POST", "/api/login/code"),
    ("POST", "/api/login/backup-code"),
    ("POST", "/api/logout"),
    ("POST", "/api/invite/check"),
    ("POST", "/api/invite/accept"),
    ("POST", "/api/password/reset-code"),
    ("POST", "/api/password/reset"),
}

ROUTES = sorted(
    (method, route.path)
    for route in app.routes
    if isinstance(route, APIRoute)
    for method in route.methods
)
PROTECTED = [route for route in ROUTES if route not in PUBLIC]


def call(client, method, path):
    url = path.replace("{code}", "abc").replace("{email}", "someone@example.com")
    return client.request(method, url, json={})


def test_there_are_protected_routes():
    assert len(PROTECTED) >= 14


@pytest.mark.parametrize("method, path", PROTECTED)
def test_protected_route_needs_a_session(client, method, path):
    assert call(client, method, path).status_code == 401


@pytest.mark.parametrize("method, path", PROTECTED)
def test_protected_route_refuses_a_fake_session(client, method, path):
    client.cookies.set("session", "made-up-token")
    assert call(client, method, path).status_code == 401


@pytest.mark.parametrize("method, path", PROTECTED)
def test_protected_route_refuses_an_expired_session(client, mailer, db, method, path):
    login(client)
    send_code(client, mailer.last_code())
    db.conn.execute("UPDATE sessions SET expires_at = datetime('now', '-1 minute')")
    assert call(client, method, path).status_code == 401


def test_login_cookie_is_not_a_session(client):
    login(client)
    client.cookies.set("session", client.cookies.get("login_check"))
    assert client.get("/api/me").status_code == 401