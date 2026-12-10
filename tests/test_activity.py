from test_admin_links import FASTAPI, LINUX, add, admin, change
from test_admin_users import (
    NEW,
    NEW_PASSWORD,
    accept,
    ask_delete_code,
    delete_me,
    invite,
    invite_token,
)
from test_auth import EMAIL, PASSWORD, client, login, mailer, send_code


def activity(client):
    return client.get("/api/admin/activity").json()["activity"]


def last(client):
    entry = activity(client)[0]
    return entry["action"], entry["target"], entry["old"], entry["new"]


def test_activity_needs_a_session(client):
    assert client.get("/api/admin/activity").status_code == 401


def test_new_activity_comes_first(admin):
    add(admin, LINUX)
    add(admin, FASTAPI)
    repos = [entry["new"] for entry in activity(admin)]
    assert repos == ["fastapi/fastapi", "torvalds/linux"]
    assert all(entry["actor"] == EMAIL for entry in activity(admin))


def test_link_actions_are_recorded(admin):
    code = add(admin, LINUX, "linux").json()["code"]
    assert last(admin) == ("Added link", "linux", None, "torvalds/linux")
    change(admin, code, "kernel", LINUX, holder=EMAIL)
    assert last(admin) == ("Changed link code", "kernel", "linux", "kernel")
    change(admin, "kernel", "kernel", FASTAPI, holder=EMAIL)
    expected = ("Changed link repo", "kernel", "torvalds/linux", "fastapi/fastapi")
    assert last(admin) == expected
    change(admin, "kernel", "kernel", FASTAPI, holder=None)
    assert last(admin) == ("Changed link holder", "kernel", EMAIL, "Guest")
    admin.delete("/api/admin/links/kernel")
    assert last(admin) == ("Deleted link", "kernel", "fastapi/fastapi", None)


def test_saving_without_changes_records_nothing(admin):
    code = add(admin, LINUX).json()["code"]
    count = len(activity(admin))
    change(admin, code, code, LINUX, holder=EMAIL)
    assert len(activity(admin)) == count


def test_failed_actions_record_nothing(admin):
    add(admin, "https://github.com/someone/missing")
    add(admin, LINUX, "admin")
    assert activity(admin) == []


def test_user_actions_are_recorded(admin, mailer):
    invite(admin)
    assert last(admin) == ("Invited user", NEW, None, "admin")
    admin.post(f"/api/admin/users/{NEW}/invite")
    assert last(admin) == ("Resent invite", NEW, None, None)
    body = {"email": "jane@new.example.com", "account_type": "admin"}
    admin.put(f"/api/admin/users/{NEW}", json=body)
    new_email = "jane@new.example.com"
    assert last(admin) == ("Changed user email", new_email, NEW, new_email)


def test_security_actions_are_recorded(admin):
    admin.post("/api/backup-codes")
    assert last(admin) == ("Made new backup codes", EMAIL, None, None)
    admin.post("/api/trusted-devices/forget")
    assert last(admin) == ("Forgot all devices", EMAIL, None, None)


def test_activity_outlives_a_deleted_account(admin, mailer):
    invite(admin)
    accept(admin, invite_token(mailer))
    ask_delete_code(admin, PASSWORD)
    delete_me(admin, mailer.last_code())
    admin.cookies.clear()
    login(admin, NEW, NEW_PASSWORD)
    send_code(admin, mailer.last_code())
    entry = activity(admin)[0]
    assert (entry["actor"], entry["action"]) == (EMAIL, "Deleted own account")