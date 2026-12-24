from fastapi.testclient import TestClient

from main import app


def ask(origin):
    return TestClient(app).options(
        "/api/links",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_vinsi_may_make_links():
    answer = ask("https://vinsi.co")
    assert answer.status_code == 200
    assert answer.headers["access-control-allow-origin"] == "https://vinsi.co"


def test_other_sites_may_not():
    answer = ask("https://example.com")
    assert "access-control-allow-origin" not in answer.headers


def test_cookies_are_not_shared():
    answer = ask("https://vinsi.co")
    assert "access-control-allow-credentials" not in answer.headers
