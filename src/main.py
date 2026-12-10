from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from links import find_code, find_repo, get_or_create_code
from repo import GitHubUnavailable, parse_repo, repo_exists
from sessions import create_session, delete_session, find_session_user
from users import check_login

app = FastAPI()

SESSION_COOKIE = "session"
SESSION_SECONDS = 12 * 60 * 60


class LinkRequest(BaseModel):
    url: str


class LoginRequest(BaseModel):
    email: str
    password: str


class Link(BaseModel):
    code: str
    repo: str
    short_url: str


def get_db(request: Request):
    return request.scope["env"].DB


async def cloudflare_fetch(url, headers):
    from workers import fetch

    return await fetch(url, headers=headers)


def get_fetch():
    return cloudflare_fetch


def get_limiter(request: Request):
    return request.scope["env"].LIMITER


async def current_user(
    db=Depends(get_db), session: str | None = Cookie(default=None)
) -> int:
    user_id = await find_session_user(db, session) if session else None
    if user_id is None:
        raise HTTPException(401, "Sign in first")
    return user_id


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/links")
async def create_link(
    body: LinkRequest,
    request: Request,
    db=Depends(get_db),
    fetch=Depends(get_fetch),
    limiter=Depends(get_limiter),
) -> Link:
    ip = request.headers.get("cf-connecting-ip", "unknown")
    if not (await limiter.limit({"key": ip})).success:
        raise HTTPException(429, "Too many new links in a minute. Wait and try again.")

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

    saved_repo = await find_repo(db, code)
    return Link(code=code, repo=saved_repo, short_url=f"{request.base_url}{code}")


@app.post("/api/login", status_code=204)
async def login(body: LoginRequest, response: Response, db=Depends(get_db)):
    user_id = await check_login(db, body.email.strip(), body.password)
    if user_id is None:
        raise HTTPException(401, "Wrong email or password")
    token = await create_session(db, user_id)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=True,
        samesite="strict",
    )


@app.post("/api/logout", status_code=204)
async def logout(
    response: Response,
    db=Depends(get_db),
    session: str | None = Cookie(default=None),
):
    if session:
        await delete_session(db, session)
    response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite="strict")


@app.get("/api/me")
async def me(user_id: int = Depends(current_user)):
    return {"user_id": user_id}


@app.get("/{code}")
async def follow_link(code: str, db=Depends(get_db)):
    repo = await find_repo(db, code)
    if repo is None:
        raise HTTPException(404, "This short link does not exist")
    return RedirectResponse(f"https://github.com/{repo}", status_code=302)