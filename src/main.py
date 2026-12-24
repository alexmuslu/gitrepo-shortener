import secrets

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from activity import list_activity, record
from backup_codes import replace_backup_codes
from codes import clean_custom_code
from email_changes import finish_email_change, start_email_change
from invites import accept_invite, cancel_invite, create_invite, invited_user
from links import (
    add_link_with_code,
    delete_link,
    find_code,
    find_holder,
    find_repo,
    get_or_create_code,
    list_links,
    update_link,
)
from mail import EmailFailed, resend_mailer
from passwords import is_strong
from repo import GitHubUnavailable, parse_repo, repo_exists
from sessions import (
    create_session,
    delete_session,
    end_all_sessions,
    find_session_user,
)
from two_step import (
    finish_login_check,
    finish_with_backup_code,
    forget_devices,
    is_trusted,
    start_login_check,
    trust_device,
)
from users import (
    ACCOUNT_TYPES,
    add_user,
    change_account_type,
    change_email,
    check_login,
    clean_email,
    count_active_admins,
    find_account_type,
    find_email,
    find_user_id,
    is_active,
    list_users,
    remove_user,
    set_password,
)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://vinsi.co", "https://www.vinsi.co"],
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)

SESSION_COOKIE = "session"
SESSION_SECONDS = 12 * 60 * 60
LOGIN_CHECK_COOKIE = "login_check"
LOGIN_CHECK_SECONDS = 10 * 60
TRUSTED_COOKIE = "trusted_device"
TRUSTED_SECONDS = 30 * 24 * 60 * 60
DELETE_CHECK_COOKIE = "delete_check"
EMAIL_CHECK_COOKIE = "email_check"
RESET_CHECK_COOKIE = "reset_check"


class LinkRequest(BaseModel):
    url: str


class AdminLinkRequest(BaseModel):
    url: str
    code: str = ""


class LinkChange(BaseModel):
    code: str
    url: str
    holder: str | None = None


class UserRequest(BaseModel):
    email: str
    account_type: str = "admin"


class InviteCheck(BaseModel):
    token: str


class InviteAnswer(BaseModel):
    token: str
    password: str


class PasswordCheck(BaseModel):
    password: str


class CodeCheck(BaseModel):
    code: str


class ResetStart(BaseModel):
    email: str


class ResetFinish(BaseModel):
    code: str
    password: str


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


def get_login_limiter(request: Request):
    return request.scope["env"].LOGIN_LIMITER


async def limit_attempts(
    request: Request, limiter=Depends(get_login_limiter)
) -> None:
    ip = request.headers.get("cf-connecting-ip", "unknown")
    if not (await limiter.limit({"key": ip})).success:
        raise HTTPException(429, "Too many attempts. Wait a minute and try again.")


LIMITED = [Depends(limit_attempts)]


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
        raise HTTPException(401, "Log in first")
    return user_id


async def check_repo(repo: str, fetch) -> None:
    try:
        exists = await repo_exists(repo, fetch)
    except GitHubUnavailable:
        raise HTTPException(502, "GitHub is not answering. Try again in a minute.")
    if not exists:
        raise HTTPException(404, f"No public repo at github.com/{repo}")


def repo_from_url(url: str) -> str:
    repo = parse_repo(url)
    if repo is None:
        raise HTTPException(400, "Paste a link like https://github.com/owner/repo")
    return repo


def custom_code(code: str) -> str:
    cleaned = clean_custom_code(code)
    if cleaned is None:
        raise HTTPException(
            400,
            "Use 1-10 letters, digits or dashes, with no dash at the start or end. "
            "Some words like admin and api are reserved.",
        )
    return cleaned


def user_fields(body: UserRequest) -> tuple[str, str]:
    email = clean_email(body.email)
    if email is None:
        raise HTTPException(400, "Type a valid email address")
    if body.account_type not in ACCOUNT_TYPES:
        raise HTTPException(400, "Unknown account type")
    return email, body.account_type


async def target_user(db, email: str) -> int:
    user_id = await find_user_id(db, email)
    if user_id is None:
        raise HTTPException(404, f"No user with the email {email}")
    return user_id


async def send_invite(db, mailer, request: Request, user_id: int, email: str) -> bool:
    token = await create_invite(db, user_id)
    link = f"{request.base_url}dashboard/invite/#token={token}"
    try:
        await mailer(
            email,
            "You are invited to gitrepo.co.nz",
            f"Set your password here: {link}\nThe link works for 48 hours.",
        )
    except EmailFailed:
        return False
    return True


def strong_password(password: str) -> None:
    if not is_strong(password):
        raise HTTPException(
            400,
            "Use 10-128 characters with a lowercase letter, an uppercase letter, "
            "a digit and a symbol, and no spaces.",
        )


async def not_last_admin(db) -> None:
    if await count_active_admins(db) <= 1:
        raise HTTPException(
            400, "You are the last admin, so your account cannot be deleted"
        )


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

    repo = repo_from_url(body.url)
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
    body: AdminLinkRequest,
    request: Request,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    fetch=Depends(get_fetch),
) -> Link:
    repo = repo_from_url(body.url)
    if code := await find_code(db, repo):
        raise HTTPException(409, f"github.com/{repo} already has the code {code}")
    await check_repo(repo, fetch)
    if body.code.strip():
        code = custom_code(body.code)
        if not await add_link_with_code(db, code, repo, user_id):
            raise HTTPException(409, f"The code {code} is already taken")
    else:
        code = await get_or_create_code(db, repo, user_id)
    saved_repo = await find_repo(db, code)
    await record(db, user_id, "Added link", code, new=saved_repo)
    return Link(code=code, repo=saved_repo, short_url=f"{request.base_url}{code}")


@app.put("/api/admin/links/{code}")
async def admin_change_link(
    code: str,
    body: LinkChange,
    request: Request,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    fetch=Depends(get_fetch),
) -> Link:
    code = code.lower()
    old_repo = await find_repo(db, code)
    if old_repo is None:
        raise HTTPException(404, "This short link does not exist")

    new_code = code if body.code.strip().lower() == code else custom_code(body.code)
    if new_code != code and await find_repo(db, new_code):
        raise HTTPException(409, f"The code {new_code} is already taken")

    repo = repo_from_url(body.url)
    if repo.lower() != old_repo.lower():
        other = await find_code(db, repo)
        if other and other != code:
            raise HTTPException(409, f"github.com/{repo} already has the code {other}")
        await check_repo(repo, fetch)
    else:
        repo = old_repo

    holder_id = None
    if body.holder:
        holder_id = await find_user_id(db, body.holder)
        if holder_id is None:
            raise HTTPException(400, f"No user with the email {body.holder}")

    old_holder = await find_holder(db, code)
    await update_link(db, code, new_code, repo, holder_id)
    new_holder = await find_holder(db, new_code)
    if new_code != code:
        await record(db, user_id, "Changed link code", new_code, code, new_code)
    if repo != old_repo:
        await record(db, user_id, "Changed link repo", new_code, old_repo, repo)
    if new_holder != old_holder:
        old_name, new_name = old_holder or "Guest", new_holder or "Guest"
        await record(db, user_id, "Changed link holder", new_code, old_name, new_name)
    return Link(code=new_code, repo=repo, short_url=f"{request.base_url}{new_code}")


@app.delete("/api/admin/links/{code}", status_code=204)
async def admin_delete_link(
    code: str, user_id: int = Depends(current_user), db=Depends(get_db)
):
    repo = await find_repo(db, code)
    if repo is None:
        raise HTTPException(404, "This short link does not exist")
    await delete_link(db, code.lower())
    await record(db, user_id, "Deleted link", code.lower(), old=repo)


@app.get("/api/admin/users")
async def admin_users(user_id: int = Depends(current_user), db=Depends(get_db)):
    return {"users": await list_users(db)}


@app.post("/api/admin/users")
async def admin_invite_user(
    body: UserRequest,
    request: Request,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    mailer=Depends(get_mailer),
):
    email, account_type = user_fields(body)
    if await find_user_id(db, email):
        raise HTTPException(409, f"There is already a user with the email {email}")
    new_id = await add_user(db, email, account_type)
    sent = await send_invite(db, mailer, request, new_id, email)
    await record(db, user_id, "Invited user", email, new=account_type)
    return {"email": email, "email_sent": sent}


@app.post("/api/admin/users/{email}/invite")
async def admin_resend_invite(
    email: str,
    request: Request,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    mailer=Depends(get_mailer),
):
    target = await target_user(db, email)
    if await is_active(db, target):
        raise HTTPException(400, "This user has already set a password")
    saved_email = await find_email(db, target)
    sent = await send_invite(db, mailer, request, target, saved_email)
    await record(db, user_id, "Resent invite", saved_email)
    return {"email": saved_email, "email_sent": sent}


async def email_check_needed(db, user_id: int, target: int) -> bool:
    if target == user_id:
        return True
    return await find_account_type(db, target) == "admin" and await is_active(
        db, target
    )


async def free_email(db, email: str, target: int) -> None:
    other = await find_user_id(db, email)
    if other and other != target:
        raise HTTPException(409, f"There is already a user with the email {email}")


async def send_email_code(
    db, mailer, user_id: int, target: int, old_email: str, new_email: str
) -> str:
    token, code = await start_email_change(db, target, user_id, new_email)
    if target == user_id:
        subject = "Your gitrepo.co.nz email is about to change"
        text = (
            f"Your code to move your account to {new_email} is {code}. "
            "It works for 10 minutes. If you did not ask for this, "
            "change your password."
        )
    else:
        asker = await find_email(db, user_id)
        subject = "An admin wants to change your gitrepo.co.nz email"
        text = (
            f"{asker} wants to change the email of your gitrepo.co.nz account "
            f"to {new_email}. Your code is {code}. It works for 10 minutes. "
            f"Give this code to {asker} only if you agree."
        )
    try:
        await mailer(old_email, subject, text)
    except EmailFailed:
        raise HTTPException(502, "Could not send the code. Try again in a minute.")
    return token


@app.put("/api/admin/users/{email}")
async def admin_change_user(
    email: str,
    body: UserRequest,
    response: Response,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    mailer=Depends(get_mailer),
):
    target = await target_user(db, email)
    new_email, account_type = user_fields(body)
    await free_email(db, new_email, target)
    old_email = await find_email(db, target)
    old_type = await find_account_type(db, target)
    needs_check = await email_check_needed(db, user_id, target)

    if account_type != old_type:
        await change_account_type(db, target, account_type)
        await record(
            db, user_id, "Changed account type", old_email, old_type, account_type
        )

    if new_email == old_email:
        return {"next": "done"}

    if not needs_check:
        await change_email(db, target, new_email)
        await cancel_invite(db, target)
        await record(db, user_id, "Changed user email", new_email, old_email, new_email)
        return {"next": "done"}

    token = await send_email_code(db, mailer, user_id, target, old_email, new_email)
    set_cookie(response, EMAIL_CHECK_COOKIE, token, LOGIN_CHECK_SECONDS)
    return {"next": "code", "sent_to": old_email}


@app.post("/api/admin/users/email-code", dependencies=LIMITED)
async def confirm_email_change(
    body: CodeCheck,
    response: Response,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    email_check: str | None = Cookie(default=None),
):
    change = None
    if email_check:
        change = await finish_email_change(db, email_check, body.code.strip(), user_id)
    if change is None:
        raise HTTPException(401, "Wrong or expired code")
    target, new_email = change
    await free_email(db, new_email, target)
    old_email = await find_email(db, target)
    await change_email(db, target, new_email)
    clear_cookie(response, EMAIL_CHECK_COOKIE)
    await record(db, user_id, "Changed user email", new_email, old_email, new_email)
    return {"email": new_email}


@app.get("/api/admin/activity")
async def admin_activity(user_id: int = Depends(current_user), db=Depends(get_db)):
    return {"activity": await list_activity(db)}


@app.post("/api/invite/check", dependencies=LIMITED)
async def check_invite(body: InviteCheck, db=Depends(get_db)):
    user_id = await invited_user(db, body.token)
    if user_id is None:
        raise HTTPException(404, "This invite link is not valid or has expired")
    return {"email": await find_email(db, user_id)}


@app.post("/api/invite/accept", status_code=204, dependencies=LIMITED)
async def answer_invite(body: InviteAnswer, db=Depends(get_db)):
    strong_password(body.password)
    if not await accept_invite(db, body.token, body.password):
        raise HTTPException(404, "This invite link is not valid or has expired")


@app.post("/api/login", dependencies=LIMITED)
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
            "Your gitrepo.co.nz login code",
            f"Your login code is {code}. It works for 10 minutes.",
        )
    except EmailFailed:
        return {"next": "backup_code"}
    return {"next": "code"}


@app.post("/api/login/code", status_code=204, dependencies=LIMITED)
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


@app.post("/api/login/backup-code", status_code=204, dependencies=LIMITED)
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


@app.post("/api/password/reset-code", dependencies=LIMITED)
async def send_reset_code(
    body: ResetStart,
    response: Response,
    db=Depends(get_db),
    mailer=Depends(get_mailer),
):
    email = clean_email(body.email)
    user_id = await find_user_id(db, email) if email else None
    if user_id and await is_active(db, user_id):
        token, code = await start_login_check(db, user_id, "reset")
        try:
            await mailer(
                await find_email(db, user_id),
                "Your gitrepo.co.nz password reset code",
                f"Your code to reset your password is {code}. It works for 10 minutes. "
                "If you did not ask for this, ignore this email.",
            )
        except EmailFailed:
            raise HTTPException(502, "Could not send the code. Try again in a minute.")
    else:
        token = secrets.token_urlsafe(32)
    set_cookie(response, RESET_CHECK_COOKIE, token, LOGIN_CHECK_SECONDS)
    return {"next": "code"}


@app.post("/api/password/reset", status_code=204, dependencies=LIMITED)
async def reset_password(
    body: ResetFinish,
    response: Response,
    db=Depends(get_db),
    reset_check: str | None = Cookie(default=None),
):
    strong_password(body.password)
    user_id = None
    if reset_check:
        user_id = await finish_login_check(
            db, reset_check, body.code.strip(), "reset"
        )
    if user_id is None:
        raise HTTPException(401, "Wrong or expired code")
    await set_password(db, user_id, body.password)
    await end_all_sessions(db, user_id)
    clear_cookie(response, RESET_CHECK_COOKIE)
    await record(db, user_id, "Reset password", await find_email(db, user_id))


@app.post("/api/backup-codes")
async def new_backup_codes(user_id: int = Depends(current_user), db=Depends(get_db)):
    codes = await replace_backup_codes(db, user_id)
    await record(db, user_id, "Made new backup codes", await find_email(db, user_id))
    return {"codes": codes}


@app.post("/api/trusted-devices/forget", status_code=204)
async def forget_trusted_devices(
    response: Response, user_id: int = Depends(current_user), db=Depends(get_db)
):
    await forget_devices(db, user_id)
    await record(db, user_id, "Forgot all devices", await find_email(db, user_id))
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
    return {
        "email": await find_email(db, user_id),
        "account_type": await find_account_type(db, user_id),
    }


@app.post("/api/me/delete-code", dependencies=LIMITED)
async def send_delete_code(
    body: PasswordCheck,
    response: Response,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    mailer=Depends(get_mailer),
):
    email = await find_email(db, user_id)
    if await check_login(db, email, body.password) != user_id:
        raise HTTPException(401, "Wrong password")
    await not_last_admin(db)
    token, code = await start_login_check(db, user_id, "delete")
    try:
        await mailer(
            email,
            "Your gitrepo.co.nz account deletion code",
            f"Your code to delete your account is {code}. It works for 10 minutes. "
            "If you did not ask for this, change your password.",
        )
    except EmailFailed:
        raise HTTPException(502, "Could not send the code. Try again in a minute.")
    set_cookie(response, DELETE_CHECK_COOKIE, token, LOGIN_CHECK_SECONDS)
    return {"email": email}


@app.delete("/api/me", status_code=204)
async def delete_my_account(
    body: CodeCheck,
    response: Response,
    user_id: int = Depends(current_user),
    db=Depends(get_db),
    delete_check: str | None = Cookie(default=None),
):
    checked = None
    if delete_check:
        checked = await finish_login_check(
            db, delete_check, body.code.strip(), "delete"
        )
    if checked != user_id:
        raise HTTPException(401, "Wrong or expired code")
    await not_last_admin(db)
    await record(db, user_id, "Deleted own account", await find_email(db, user_id))
    await remove_user(db, user_id)
    for cookie in [SESSION_COOKIE, TRUSTED_COOKIE, DELETE_CHECK_COOKIE]:
        clear_cookie(response, cookie)


@app.get("/{code}")
async def follow_link(code: str, db=Depends(get_db)):
    repo = await find_repo(db, code)
    if repo is None:
        raise HTTPException(404, "This short link does not exist")
    return RedirectResponse(f"https://github.com/{repo}", status_code=302)