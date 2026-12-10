from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from links import find_code, get_or_create_code
from repo import GitHubUnavailable, parse_repo, repo_exists

app = FastAPI()


class LinkRequest(BaseModel):
    url: str


class Link(BaseModel):
    code: str
    repo: str
    short_url: str


def get_db(request: Request):
    """The D1 database that Cloudflare gives the worker."""
    return request.scope["env"].DB


async def cloudflare_fetch(url, headers):
    from workers import fetch  # exists only on Cloudflare

    return await fetch(url, headers=headers)


def get_fetch():
    return cloudflare_fetch


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/links")
async def create_link(
    body: LinkRequest,
    request: Request,
    db=Depends(get_db),
    fetch=Depends(get_fetch),
) -> Link:
    repo = parse_repo(body.url)
    if repo is None:
        raise HTTPException(400, "Paste a link like https://github.com/owner/repo")

    code = await find_code(db, repo)
    if code is None:
        try:
            exists = await repo_exists(repo, fetch)
        except GitHubUnavailable:
            raise HTTPException(502, "GitHub is not answering. Try again in a minute.")
        if not exists:
            raise HTTPException(404, f"No public repo at github.com/{repo}")
        code = await get_or_create_code(db, repo)

    return Link(code=code, repo=repo, short_url=f"{request.base_url}{code}")