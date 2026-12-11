# gitrepo.co.nz

Short links for public GitHub repositories. Live at [gitrepo.co.nz](https://gitrepo.co.nz).

Paste `https://github.com/owner/repo` and get a link like `gitrepo.co.nz/k3x9qa` that redirects to the repo.

## Features

**Public site**
- Six-character codes. Each repo has one code, so the same repo always gets the same link.
- Checks that the repo exists and is public before making a link.
- At most 10 new links a minute from one IP address.

**Admin panel** at `/admin`, reached from the Login button on the home page
- **Links:** search, add with an optional custom code (1-10 characters), change the code, target repo or holder, delete.
- **Users:** invite by email, change email or account type. An email change needs a code sent to the account's current address.
- **Activity:** who changed what and when, with old and new values.
- **Security:** new backup codes, forget trusted devices, delete your own account (password and email code).

**Login**
- Password, then a 6-digit code by email. A device can be trusted for 30 days.
- 10 single-use backup codes for when email does not work.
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

**Serverless with no fixed cost.** Everything runs on free plans: no server to patch or keep running, and the app scales with traffic on its own.

**Static pages never run Python.** HTML, CSS and JavaScript are served by Cloudflare before the Worker starts, so only API calls and redirects use Worker CPU time.

**One code per repo.** A unique index on the repo owner and name (case-insensitive) means the same repo always gets the same link and the table never holds duplicates.

**Codes that are easy to read.** Generated codes leave out look-alike characters (`0`, `o`, `1`, `l`, `i`) and always mix letters and digits, so all-letter words stay free for custom codes. Custom codes cannot use reserved words such as `admin`, `api` or `login`, so a short link can never hide a page of the site.

**Repo check without a GitHub token.** The app asks GitHub's git endpoint whether a repo can be cloned. There is no API key to leak and no API quota to run out of, and a GitHub outage returns a clear error instead of a wrong answer.

**Only hashes are stored.** Session tokens, email codes, invite links and backup codes are saved as SHA-256 hashes, so a copy of the database cannot be used to log in. Passwords are salted and stored as `sha256$salt$hash`, so the algorithm can be changed later without breaking old accounts.

**Extra checks for risky actions.** Deleting your account needs your password and an email code. An email change needs a code sent to the account's current address, so one admin cannot take over another admin's account.

**Invite links that do not leak.** The invite token is in the part of the URL after `#`, which browsers never send to the server or to other sites. The page removes it from the address bar once it is used.

**The database keeps itself consistent.** Foreign keys are enforced, and a trigger removes a deleted user's sessions, codes and invites and hands their links to Guest, even when the user is deleted by hand in the D1 console.

**Lists come back as one value.** List queries build a single JSON value in SQLite (`json_group_array`), which avoids converting many JavaScript objects into Python inside the Worker.

**Built to be tested.** The database, mailer, GitHub check and rate limiters are passed in with FastAPI dependencies, so tests swap in fakes. Tests run against SQLite with every real migration applied, and one test finds every route on its own and checks that each protected one refuses requests without a session, so new routes are covered without extra work.

**Safe deploys.** Every push runs the tests first. Branches deploy to a separate dev Worker and database; only `main` reaches production. Migrations run before the new code is deployed.

**Backups that cannot leak.** The repo is public, so the weekly backup is encrypted before it is uploaded and the passphrase never appears on the command line. It runs at 3:17 on Sunday morning, New Zealand time, when traffic is lowest.

**Keys with the least power they need.** Dev and production have separate Resend keys that can only send email, and every secret lives in GitHub or Cloudflare, never in the repo.

## Project layout

```
src/              FastAPI app (main.py) and one module per job: links, users, sessions, mail ...
public/           Public site; public/admin/ is the admin panel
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
| `login_codes`, `trusted_devices` | Email codes (10 minutes, 5 tries) and trusted devices (30 days) |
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

It asks for an email and password and prints an `INSERT`. Run it in the D1 console. Then log in at `/admin` and make backup codes in the Security tab.

**Reset a lost password**

Run the script again with the same email and copy the `sha256$...` value from its output:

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