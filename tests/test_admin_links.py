import pytest

from main import app, get_fetch, get_limiter
from test_api import FakeLimiter, fake_fetch
from test_auth import EMAIL, client, mailer, sign_in


@pytest.fixture
def admin(client, mailer):
    app.dependency_overrides[get_fetch] = lambda: fake_fetch
    app.dependency_overrides[get_limiter] = lambda: FakeLimiter()
    sign_in(client, mailer)
    return client


def add(client, url):
    return client.post("/api/admin/links", json={"url": url})


def listed(client, search=""):
    return client.get("/api/admin/links", params={"search": search}).json()["links"]


def test_links_need_a_session(client):
    assert client.get("/api/admin/links").status_code == 401
    assert add(client, "https://github.com/torvalds/linux").status_code == 401


def test_admin_adds_a_link(admin):
    response = add(admin, "https://github.com/torvalds/linux")
    assert response.status_code == 200
    link = listed(admin)[0]
    assert link["code"] == response.json()["code"]
    assert link["repo"] == "torvalds/linux"
    assert link["creator"] == EMAIL
    assert link["holder"] == EMAIL


def test_guest_links_have_no_owner(admin):
    admin.post("/api/links", json={"url": "https://github.com/torvalds/linux"})
    link = listed(admin)[0]
    assert link["creator"] is None
    assert link["holder"] is None


def test_existing_repo_is_refused(admin):
    code = add(admin, "https://github.com/torvalds/linux").json()["code"]
    response = add(admin, "https://github.com/Torvalds/Linux")
    assert response.status_code == 409
    assert code in response.json()["detail"]


@pytest.mark.parametrize(
    "url, status",
    [
        ("https://example.com/torvalds/linux", 400),
        ("https://github.com/someone/missing", 404),
        ("https://github.com/github/down", 502),
    ],
)
def test_bad_repos_are_refused(admin, url, status):
    assert add(admin, url).status_code == status
    assert listed(admin) == []


def test_search_by_code_or_repo(admin):
    code = add(admin, "https://github.com/torvalds/linux").json()["code"]
    assert len(listed(admin, "torvalds")) == 1
    assert len(listed(admin, "LINUX")) == 1
    assert len(listed(admin, code)) == 1
    assert listed(admin, "nothing-like-this") == []


def test_empty_list(admin):
    assert listed(admin) == []