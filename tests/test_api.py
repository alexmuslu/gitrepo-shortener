from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from main import app, get_db, get_fetch

PUBLIC_REPOS = {"torvalds/linux"}


async def fake_fetch(url, headers):
    """Pretends to be GitHub: only the repos in PUBLIC_REPOS exist."""
    repo = url.removeprefix("https://github.com/").split(".git/")[0]
    if repo == "github/down":
        return SimpleNamespace(status=503)
    return SimpleNamespace(status=200 if repo in PUBLIC_REPOS else 401)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_fetch] = lambda: fake_fetch
    yield TestClient(app)
    app.dependency_overrides.clear()


def create(client, url):
    return client.post("/api/links", json={"url": url})


def test_create_link(client):
    response = create(client, "https://github.com/torvalds/linux")
    assert response.status_code == 200
    link = response.json()
    assert link["repo"] == "torvalds/linux"
    assert link["short_url"] == f"http://testserver/{link['code']}"


def test_same_repo_same_link(client):
    first = create(client, "https://github.com/torvalds/linux")
    second = create(client, "https://github.com/Torvalds/Linux/tree/master")
    assert first.json()["code"] == second.json()["code"]


@pytest.mark.parametrize("url,status", [
    ("torvalds/linux", 400),
    ("https://github.com/torvalds/no-such-repo", 404),
    ("https://github.com/github/down", 502),
])
def test_errors(client, url, status):
    response = create(client, url)
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)

def test_repo_is_returned_as_saved(client):
    create(client, "https://github.com/torvalds/linux")
    response = create(client, "https://github.com/Torvalds/Linux")
    assert response.json()["repo"] == "torvalds/linux"


def test_follow_link(client):
    code = create(client, "https://github.com/torvalds/linux").json()["code"]
    response = client.get(f"/{code}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://github.com/torvalds/linux"


def test_unknown_code(client):
    assert client.get("/zzzzz9").status_code == 404