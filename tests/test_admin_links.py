import pytest

from main import app, get_fetch, get_limiter
from test_api import FakeLimiter, fake_fetch
from test_auth import EMAIL, client, mailer, sign_in


@pytest.fixture
def admin(client, mailer, monkeypatch):
    monkeypatch.setattr("test_api.PUBLIC_REPOS", {"torvalds/linux", "fastapi/fastapi"})
    app.dependency_overrides[get_fetch] = lambda: fake_fetch
    app.dependency_overrides[get_limiter] = lambda: FakeLimiter()
    sign_in(client, mailer)
    return client


LINUX = "https://github.com/torvalds/linux"
FASTAPI = "https://github.com/fastapi/fastapi"


def add(client, url, code=""):
    return client.post("/api/admin/links", json={"url": url, "code": code})


def change(client, code, new_code, url, holder=None):
    body = {"code": new_code, "url": url, "holder": holder}
    return client.put(f"/api/admin/links/{code}", json=body)


def listed(client, search=""):
    return client.get("/api/admin/links", params={"search": search}).json()["links"]


def test_links_need_a_session(client):
    assert client.get("/api/admin/links").status_code == 401
    assert add(client, LINUX).status_code == 401


def test_admin_adds_a_link(admin):
    response = add(admin, LINUX)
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
    code = add(admin, LINUX).json()["code"]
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
    code = add(admin, LINUX).json()["code"]
    assert len(listed(admin, "torvalds")) == 1
    assert len(listed(admin, "LINUX")) == 1
    assert len(listed(admin, code)) == 1
    assert listed(admin, "nothing-like-this") == []


def test_empty_list(admin):
    assert listed(admin) == []


@pytest.fixture
def linux(admin):
    return add(admin, LINUX).json()["code"]


def test_admin_adds_a_custom_code(admin):
    assert add(admin, LINUX, "Linux").json()["code"] == "linux"
    redirect = admin.get("/linux", follow_redirects=False)
    assert redirect.headers["location"] == "https://github.com/torvalds/linux"


@pytest.mark.parametrize("code", ["admin", "-bad", "much-too-long", "no space"])
def test_bad_custom_codes_are_refused(admin, code):
    assert add(admin, LINUX, code).status_code == 400
    assert listed(admin) == []


def test_taken_custom_code_is_refused(admin):
    add(admin, LINUX, "same")
    assert add(admin, FASTAPI, "same").status_code == 409


def test_change_the_code(admin, linux):
    assert change(admin, linux, "linux", LINUX).json()["code"] == "linux"
    assert admin.get("/linux", follow_redirects=False).status_code == 302
    assert admin.get(f"/{linux}", follow_redirects=False).status_code == 404


def test_code_cannot_take_another_links_code(admin, linux):
    other = add(admin, FASTAPI).json()["code"]
    assert change(admin, other, linux, FASTAPI).status_code == 409


def test_change_the_holder(admin, linux):
    change(admin, linux, linux, LINUX, holder=None)
    assert listed(admin)[0]["holder"] is None
    change(admin, linux, linux, LINUX, holder=EMAIL)
    assert listed(admin)[0]["holder"] == EMAIL


def test_unknown_holder_is_refused(admin, linux):
    response = change(admin, linux, linux, LINUX, holder="nobody@example.com")
    assert response.status_code == 400


def test_change_the_repo(admin, linux):
    assert change(admin, linux, linux, FASTAPI).json()["repo"] == "fastapi/fastapi"
    assert listed(admin)[0]["repo"] == "fastapi/fastapi"


def test_missing_new_repo_is_refused(admin, linux):
    response = change(admin, linux, linux, "https://github.com/someone/missing")
    assert response.status_code == 404
    assert listed(admin)[0]["repo"] == "torvalds/linux"


def test_repo_keeps_one_code(admin, linux):
    other = add(admin, FASTAPI).json()["code"]
    response = change(admin, other, other, LINUX)
    assert response.status_code == 409
    assert linux in response.json()["detail"]


def test_delete_a_link(admin, linux):
    assert admin.delete(f"/api/admin/links/{linux}").status_code == 204
    assert listed(admin) == []
    assert admin.get(f"/{linux}", follow_redirects=False).status_code == 404


def test_missing_link_cannot_change(admin):
    assert change(admin, "nothing", "nothing", LINUX).status_code == 404
    assert admin.delete("/api/admin/links/nothing").status_code == 404


def test_editing_needs_a_session(client):
    assert change(client, "abc", "abc", LINUX).status_code == 401
    assert client.delete("/api/admin/links/abc").status_code == 401
    assert client.get("/api/admin/users").status_code == 401


def test_users_for_the_holder_list(admin):
    users = admin.get("/api/admin/users").json()["users"]
    assert [user["email"] for user in users] == [EMAIL]