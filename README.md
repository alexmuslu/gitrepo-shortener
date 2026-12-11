# gitrepo.co.nz

Short links for public GitHub repositories. Live at [gitrepo.co.nz](https://gitrepo.co.nz).

Paste `https://github.com/owner/repo` and get a link like `gitrepo.co.nz/k3x9qa` that redirects to the repo.

## Features

**Public site**
- Six-character codes. Each repo has one code, so the same repo always gets the same link.
- Checks that the repo exists and is public before making a link.
- At most 10 new links a minute from one IP address.

**Dashboard** at `/dashboard`, reached from the Login button on the home page (`/login`). Admins see these tabs:
- **Links:** search, add with an optional custom code (1-10 characters), change the code, target repo or holder, delete.
- **Users:** invite by email, change email or account type. An email change needs a code sent to the account's current address.
- **Activity:** who changed what and when, with old and new values.
- **Security:** new backup codes, forget trusted devices, delete your own account (password and email code).

**Login**
- Password, then a 6-digit code by email. A device can be trusted for 30 days.
- 10 single-use backup codes for when email does not work.
- Forgot password: a 6-digit code by email sets a new password and logs out every session.
- At most 5 login attempts a minute from one IP address.

## Architecture

```mermaid
flowchart LR
    user["Browser"] --> edge["Cloudflare"]
    edge -->|"pages, css, js"| assets["Static assets: public/"]
    edge -->|"/api and short codes"| worker["Python Worker: FastAPI"]
    worker --> db[("D1: SQLite")]
    worker -->|"does the repo exist?"| github["GitHub"]
    worker -->|"login and invite emails"| resend["Resend"]
    actions["GitHub Actions"] -->|"test, migrate, deploy"| worker
    actions -->|"weekly encrypted export"| backup[("Backup artifact")]
```

Running costs are zero apart from the domain: everything runs on free plans.

## Technologies

| Area | What it uses |
|---|---|
| Runtime | Cloudflare Workers, Python 3.13 on Pyodide (WebAssembly) |
| Web framework | FastAPI, Pydantic request models |
| Database | Cloudflare D1 (SQLite): migrations, foreign keys, `CHECK` constraints, `COLLATE NOCASE`, a trigger, JSON aggregation |
| Frontend | HTML, CSS and JavaScript modules with no build step, served as Workers static assets |
| Email | Resend HTTP API, sending domain verified with SPF and DKIM |
| Login | Salted SHA-256 password hashes, 6-digit email codes (two-factor), trusted-device tokens, single-use backup codes |
| Sessions and secrets | Random tokens from Python `secrets`, constant-time comparison with `hmac.compare_digest`, `HttpOnly` + `Secure` + `SameSite=Strict` cookies |
| Abuse protection | Workers Rate Limiting bindings, per IP address |
| Repo check | Git smart HTTP endpoint (`info/refs?service=git-upload-pack`), no GitHub API token |
| CI/CD | GitHub Actions, GitHub environments, `uv`, `pywrangler` |
| Tests | pytest, FastAPI `TestClient`, dependency overrides with fakes, in-memory SQLite |
| Backups | D1 Time Travel, `wrangler d1 export`, GPG (AES-256), GitHub Actions artifacts |
| Dependencies | Dependabot for `uv` and GitHub Actions, with a 7-day cooldown |
| Docs | Mermaid diagrams |

## Design decisions

- **Serverless, no fixed cost:** free plans only, no server to patch, scales on its own.
- **Static pages skip Python:** Cloudflare serves HTML, CSS and JS; the Worker only runs for API calls and redirects.
- **One page, one dashboard:** `/login` and `/dashboard` are the same static page; every account type lands on `/dashboard` and sees the tabs for its type.
- **One code per repo:** a case-insensitive unique index keeps the same repo on the same link.
- **Readable codes:** no look-alike characters (`0`, `o`, `1`, `l`, `i`), always letters and digits.
- **Reserved words:** custom codes cannot be `admin`, `api`, `login`, `dashboard` and similar, so a link never hides a page.
- **No GitHub token:** repos are checked through the public git endpoint, so there is no key to leak or quota to hit.
- **Only hashes stored:** sessions, codes, invites and backup codes are SHA-256 hashes; a database copy cannot log anyone in.
- **Future-proof passwords:** stored as `sha256$salt$hash`, so the algorithm can change later.
- **Single-purpose codes:** login, password reset and account deletion codes are kept apart, so one cannot be used for another.
- **Extra checks for risky actions:** account deletion needs password and email code; email changes need a code from the current address.
- **Invite tokens stay private:** they sit after `#` in the URL, so they never reach the server or other sites.
- **Self-cleaning database:** foreign keys plus a trigger tidy up after a user is deleted, even from the D1 console.
- **One JSON value per list:** SQLite builds the list, so the Worker does not convert many JavaScript objects.
- **Built to be tested:** database, mailer, GitHub check and rate limiters are injected, so tests use fakes.
- **Real schema in tests:** every migration runs on in-memory SQLite before the tests.
- **Routes checked automatically:** one test finds every route and checks protected ones refuse requests without a session.
- **Safe deploys:** tests first, branches go to dev, only `main` reaches production, migrations before code.
- **Backups that cannot leak:** encrypted before upload, passphrase never on the command line, run at a quiet hour.
- **Least-power keys:** separate send-only Resend keys for dev and prod; secrets live in GitHub or Cloudflare, never in the repo.

## Project layout

```
src/              FastAPI app (main.py) and one module per job: links, users, sessions, mail ...
public/           Public site; public/dashboard/ is the login page and dashboard; _redirects serves /login
migrations/       D1 migrations, applied in order by the deploy workflow
scripts/          create_admin.py prints the SQL for a new admin
tests/            pytest suite
.github/          Test and deploy, weekly backup, Dependabot
wrangler.jsonc    Worker settings for dev and prod
```

## Run the tests

```bash
uv sync
uv run pytest
```

The tests run against in-memory SQLite with every migration applied, so they check the real schema and triggers.

## Deploy

Deploys only run in GitHub Actions.

| Push to | What happens |
|---|---|
| A `v*` branch | Tests, then migrations and deploy to **dev** |
| `main` | Tests, then migrations and deploy to **prod** |

Settings the workflows need:

| Name | Where | What for |
|---|---|---|
| `CLOUDFLARE_API_TOKEN` | GitHub secret | Deploys and migrations |
| `CLOUDFLARE_ACCOUNT_ID` | GitHub secret | Deploys and migrations |
| `BACKUP_PASSPHRASE` | GitHub secret | Encrypts the weekly backup |
| `RESEND_API_KEY` | Cloudflare Worker secret, dev and prod separately | Sends emails |

## Database

| Table | Holds |
|---|---|
| `links` | Code, repo owner and name, creator, holder |
| `users` | Email, salted SHA-256 password hash, account type |
| `sessions` | Hashed session tokens, 12 hours |
| `login_codes`, `trusted_devices` | Email codes for login, password reset and account deletion (10 minutes, 5 tries) and trusted devices (30 days) |
| `backup_codes` | Hashed single-use backup codes |
| `invites` | Hashed invite tokens, 48 hours |
| `email_changes` | Email changes waiting for a code |
| `activity` | Admin activity log |

Tokens and codes are stored only as SHA-256 hashes. Session cookies are `HttpOnly`, `Secure` and `SameSite=Strict`.

## Runbook

Run SQL in the Cloudflare dashboard: **Storage & databases → D1 → database → Console**. Check the database ID before running anything: dev and prod look alike.

**Create the first admin**

```bash
PYTHONPATH=src uv run python scripts/create_admin.py
```

It asks for an email and password and prints an `INSERT`. Run it in the D1 console. Then log in at `/login` and make backup codes in the Security tab.

**Reset a lost password**

Use **Forgot password?** on the login page. If email does not work, use the console: run the script again with the same email and copy the `sha256$...` value from its output:

```sql
UPDATE users SET password_hash = 'sha256$...' WHERE email = 'name@example.com';
```

**Delete a user**

The panel cannot delete other users. In the console:

```sql
DELETE FROM users WHERE email = 'name@example.com';
```

A trigger removes their sessions, codes, devices, invites and pending email changes, and sets their links' creator and holder to Guest. Console changes are not in the activity log.

**Restore the database**

- **Last 7 days:** D1 Time Travel can restore any minute:
  `wrangler d1 time-travel restore gitrepo-shortener-prod --env prod --timestamp=2026-12-11T03:00:00Z`
- **Older:** download a `prod-backup-*` artifact from the "Back up the database" workflow, decrypt it with `gpg --decrypt backup.sql.gpg > backup.sql` and import it into an empty database with `wrangler d1 execute <database> --remote --file backup.sql`. Backups are kept for 90 days.

## License

[MIT](LICENSE)