from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from backup_codes import replace_backup_codes
from links import find_code, find_repo, get_or_create_code, list_links
from mail import EmailFailed, resend_mailer
from repo import GitHubUnavailable, parse_repo, repo_exists
from sessions import create_session, delete_session, find_session_user
from two_step import (
    finish_login_check,
    finish_with_backup_code,
    forget_devices,
    is_trusted,
    start_login_check,
    trust_device,
)
from users import check_login, find_email

app = FastAPI()

SESSION_COOKIE = "session"
SESSION_SECONDS = 12 * 60 * 60
LOGIN_CHECK_COOKIE = "login_check"
LOGIN_CHECK_SECONDS = 10 * 60
TRUSTED_COOKIE = "trusted_device"
TRUSTED_SECONDS = 30 * 24 * 60 * 60


class LinkRequest(BaseModel):
    url: str


class LoginRequest(BaseModel):
    email: str
    password: str


class CodeRequest(BaseModel):
    code: str
    trust_device: bool = False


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


async def cloudflare_post(url, headers, body):
    from workers import fetch

    return await fetch(url, method="POST", headers=headers, body=body)


def get_mailer(request: Request):
    return resend_mailer(request.scope["env"].RESEND_API_KEY, cloudflare_post)


def set_cookie(response: Response, name: str, value: str, seconds: int):
    response.set_cookie(
        name, value, max_age=seconds, httponly=True, secure=True, samesite="strict"
    )


def clear_cookie(response: Response, name: str):
    response.delete_cookie(name, httponly=True, secure=True, samesite="strict")


async def start_session(db, response: Response, user_id: int):
    token = await create_session(db, user_id)
    set_cookie(response, SESSION_COOKIE, token, SESSION_SECONDS)


async def finish_sign_in(db, response: Response, user_id: int | None, trust: bool):
    if user_id is None:
        raise HTTPException(401, "Wrong or expired code")
    clear_cookie(response, LOGIN_CHECK_COOKIE)
    await start_session(db, response, user_id)
    if trust:
        token = await trust_device(db, user_id)
        set_cookie(response, TRUSTED_COOKIE, token, TRUSTED_SECONDS)


async def current_user(
    db=Depends(get_db), session: str | None = Cookie(default=None)
) -> int:
    user_id = await find_session_user(db, session) if session else None
    if user_id is None:
        raise HTTPException(401, "Sign in first")
    return user_id


async def check_repo(repo: str, fetch) -> None:
    try:
        exists = await repo_exists(repo, fetch)
    except GitHubUnavailable:
        raise HTTPException(502, "GitHub is not answering. Try again in a minute.")
    if not exists:
        raise HTTPException(404, f"No public repo at github.com/{repo}")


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
        await check_repo(repo, fetch)
        code = await get_or_create_code(db, repo)

    saved_repo = await find_repo(db, code)
    return Link(code=code, repo=saved_repo, short_url=f"{request.base_url}{code}")


@app.get("/api/admin/links")
async def admin_links(
    search: str = "", user_id: int = Depends(current_user), db=Depends(get_db)
):
    return {"links": await list_links(db, search)}


@app.post("/api/admin/links")
async def admin_add_link(
    body: LinkRequest,
    request: Request,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    fetch=Depends(get_fetch),
) -> Link:
    repo = parse_repo(body.url)
    if repo is None:
        raise HTTPException(400, "Paste a link like https://github.com/owner/repo")
    if code := await find_code(db, repo):
        raise HTTPException(409, f"github.com/{repo} already has the code {code}")
    await check_repo(repo, fetch)
    code = await get_or_create_code(db, repo, user_id)
    saved_repo = await find_repo(db, code)
    return Link(code=code, repo=saved_repo, short_url=f"{request.base_url}{code}")


@app.post("/api/login")
async def login(
    body: LoginRequest,
    response: Response,
    db=Depends(get_db),
    mailer=Depends(get_mailer),
    trusted_device: str | None = Cookie(default=None),
):
    user_id = await check_login(db, body.email.strip(), body.password)
    if user_id is None:
        raise HTTPException(401, "Wrong email or password")

    if trusted_device and await is_trusted(db, trusted_device, user_id):
        await start_session(db, response, user_id)
        return {"next": "done"}

    token, code = await start_login_check(db, user_id)
    set_cookie(response, LOGIN_CHECK_COOKIE, token, LOGIN_CHECK_SECONDS)
    try:
        await mailer(
            await find_email(db, user_id),
            "Your gitrepo.co.nz sign-in code",
            f"Your sign-in code is {code}. It works for 10 minutes.",
        )
    except EmailFailed:
        return {"next": "backup_code"}
    return {"next": "code"}


@app.post("/api/login/code", status_code=204)
async def confirm_code(
    body: CodeRequest,
    response: Response,
    db=Depends(get_db),
    login_check: str | None = Cookie(default=None),
):
    user_id = None
    if login_check:
        user_id = await finish_login_check(db, login_check, body.code.strip())
    await finish_sign_in(db, response, user_id, body.trust_device)


@app.post("/api/login/backup-code", status_code=204)
async def confirm_backup_code(
    body: CodeRequest,
    response: Response,
    db=Depends(get_db),
    login_check: str | None = Cookie(default=None),
):
    user_id = None
    if login_check:
        user_id = await finish_with_backup_code(db, login_check, body.code)
    await finish_sign_in(db, response, user_id, body.trust_device)


@app.post("/api/backup-codes")
async def new_backup_codes(user_id: int = Depends(current_user), db=Depends(get_db)):
    return {"codes": await replace_backup_codes(db, user_id)}


@app.post("/api/trusted-devices/forget", status_code=204)
async def forget_trusted_devices(
    response: Response, user_id: int = Depends(current_user), db=Depends(get_db)
):
    await forget_devices(db, user_id)
    clear_cookie(response, TRUSTED_COOKIE)


@app.post("/api/logout", status_code=204)
async def logout(
    response: Response,
    db=Depends(get_db),
    session: str | None = Cookie(default=None),
):
    if session:
        await delete_session(db, session)
    clear_cookie(response, SESSION_COOKIE)


@app.get("/api/me")
async def me(user_id: int = Depends(current_user), db=Depends(get_db)):
    return {"email": await find_email(db, user_id)}


@app.get("/{code}")
async def follow_link(code: str, db=Depends(get_db)):
    repo = await find_repo(db, code)
    if repo is None:
        raise HTTPException(404, "This short link does not exist")
    return RedirectResponse(f"https://github.com/{repo}", status_code=302)