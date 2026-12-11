const $ = (id) => document.getElementById(id);
const screens = ["sign-in", "check", "reset", "panel"];
let useBackup = false;
let myEmail = "";
const onLogin = location.pathname.startsWith("/login");
if (onLogin) document.title = "Login · gitrepo.co.nz";

function show(name) {
  for (const screen of screens) $(screen).hidden = screen !== name;
  if (name !== "sign-in") $("sign-in-note").textContent = "Log in to your account.";
  document.querySelectorAll(".error").forEach((el) => (el.textContent = ""));
}

async function call(path, body, method) {
  const options = { method: method ?? (body === undefined ? "GET" : "POST") };
  if (body !== undefined) {
    options.headers = { "content-type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Check what you typed and try again.";
    throw new Error(detail);
  }
  return data;
}

function busy(form, on) {
  form.querySelector("button").disabled = on;
}

function openTab(name) {
  document.querySelectorAll(".tabs button").forEach((tab) => {
    tab.setAttribute("aria-selected", tab.dataset.tab === name);
  });
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.hidden = tab.id !== `tab-${name}`;
  });
  if (name === "users") loadUsers().catch((error) => ($("users-note").textContent = error.message));
  if (name === "activity") {
    loadActivity().catch((error) => ($("activity-note").textContent = error.message));
  }
}

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text ?? "Guest";
  if (className) td.className = className;
  if (text == null) td.classList.add("guest");
  return td;
}

function shortDate(value) {
  const date = new Date(value.replace(" ", "T") + "Z");
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

function button(text, className, onClick) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = `${className} small`;
  element.textContent = text;
  element.addEventListener("click", onClick);
  return element;
}

let editing = null;

async function openEdit(link) {
  editing = link.code;
  const users = (await call("/api/admin/users")).users;
  const guest = new Option("Guest", "");
  $("edit-holder").replaceChildren(guest, ...users.map((user) => new Option(user.email, user.email)));
  $("edit-holder").value = link.holder ?? "";
  $("edit-title").textContent = link.code;
  $("edit-code").value = link.code;
  $("edit-url").value = `https://github.com/${link.repo}`;
  $("edit-form").querySelector(".error").textContent = "";
  $("edit-form").hidden = false;
  $("edit-code").focus();
}

async function removeLink(link) {
  if (!confirm(`Delete ${link.code}? The short link will stop working.`)) return;
  try {
    await call(`/api/admin/links/${encodeURIComponent(link.code)}`, undefined, "DELETE");
    $("links-note").textContent = `Deleted ${link.code}`;
    if (editing === link.code) $("edit-form").hidden = true;
    await loadLinks();
  } catch (error) {
    $("links-note").textContent = error.message;
  }
}

async function loadLinks() {
  const search = encodeURIComponent($("search").value);
  const data = await call(`/api/admin/links?search=${search}`);
  $("links-body").replaceChildren(...data.links.map((link) => {
    const row = document.createElement("tr");
    row.append(
      cell(link.code, "code"),
      cell(link.repo),
      cell(link.holder),
      cell(link.creator),
      cell(shortDate(link.created_at)),
    );
    const acts = document.createElement("td");
    acts.className = "acts";
    acts.append(
      button("Edit", "plain", () => openEdit(link)),
      button("Delete", "danger", () => removeLink(link)),
    );
    row.append(acts);
    return row;
  }));
  $("links-empty").hidden = data.links.length > 0;
}

function hoursLeft(value) {
  const ms = new Date(value.replace(" ", "T") + "Z") - Date.now();
  return Math.ceil(ms / 3600000);
}

function userStatus(user) {
  if (user.active) return "Active";
  const hours = user.invite_expires_at ? hoursLeft(user.invite_expires_at) : 0;
  return hours > 0 ? `Invited, expires in ${hours} h` : "Invite expired";
}

let editingUser = null;

function openUserEdit(user) {
  editingUser = user.email;
  $("user-email").value = user.email;
  $("user-type").value = user.account_type;
  $("user-form").querySelector(".error").textContent = "";
  $("email-check").hidden = true;
  $("user-form").hidden = false;
  $("user-email").focus();
}

async function resendInvite(user) {
  try {
    const data = await call(`/api/admin/users/${encodeURIComponent(user.email)}/invite`, {});
    $("users-note").textContent = data.email_sent
      ? `A new invite went to ${data.email}. The old link no longer works.`
      : "The email could not be sent. Try again in a minute.";
    await loadUsers();
  } catch (error) {
    $("users-note").textContent = error.message;
  }
}

async function loadUsers() {
  const data = await call("/api/admin/users");
  $("users-body").replaceChildren(...data.users.map((user) => {
    const me = user.email.toLowerCase() === myEmail.toLowerCase();
    const row = document.createElement("tr");
    const email = cell(user.email);
    if (me) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = "you";
      email.append(badge);
    }
    const status = cell(userStatus(user));
    if (!user.active) status.classList.add("guest");
    row.append(email, cell(user.account_type), status, cell(shortDate(user.created_at)));
    const acts = document.createElement("td");
    acts.className = "acts";
    acts.append(button("Edit", "plain", () => openUserEdit(user)));
    if (!user.active) acts.append(button("Resend invite", "plain", () => resendInvite(user)));
    row.append(acts);
    return row;
  }));
}

function shortTime(value) {
  const date = new Date(value.replace(" ", "T") + "Z");
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function loadActivity() {
  const data = await call("/api/admin/activity");
  $("activity-body").replaceChildren(...data.activity.map((entry) => {
    const row = document.createElement("tr");
    row.append(
      cell(shortTime(entry.created_at)),
      cell(entry.actor),
      cell(entry.action),
      cell(entry.target, "code"),
      cell(entry.old ?? "–"),
      cell(entry.new ?? "–"),
    );
    return row;
  }));
  $("activity-empty").hidden = data.activity.length > 0;
}

function resetDelete() {
  $("delete-start").hidden = false;
  $("delete-finish").hidden = true;
}

async function openPanel() {
  let me;
  try {
    me = await call("/api/me");
  } catch {
    if (onLogin) show("sign-in");
    else location.replace("/login");
    return;
  }
  if (onLogin) {
    location.replace("/dashboard/");
    return;
  }
  myEmail = me.email;
  $("who").textContent = me.email;
  const admin = me.account_type === "admin";
  document.querySelectorAll("[data-admin]").forEach((el) => (el.hidden = !admin));
  resetDelete();
  show("panel");
  openTab(admin ? "links" : "security");
  if (admin) await loadLinks().catch((error) => ($("links-note").textContent = error.message));
}

function openCheck(next) {
  useBackup = next === "backup_code";
  $("check-note").textContent = useBackup
    ? "We could not send the email. Use one of your backup codes."
    : `We sent a 6-digit code to ${$("email").value.trim()}. It works for 10 minutes.`;
  $("code-label").textContent = useBackup ? "Backup code" : "Login code";
  $("code").classList.toggle("code", !useBackup);
  $("code").value = "";
  $("use-backup").hidden = useBackup;
  show("check");
  $("code").focus();
}

$("sign-in-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const data = await call("/api/login", {
      email: $("email").value,
      password: $("password").value,
    });
    $("password").value = "";
    if (data.next === "done") await openPanel();
    else openCheck(data.next);
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("check-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const path = useBackup ? "/api/login/backup-code" : "/api/login/code";
    await call(path, { code: $("code").value, trust_device: $("trust").checked });
    await openPanel();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("use-backup").addEventListener("click", (event) => {
  event.preventDefault();
  openCheck("backup_code");
  $("check-note").textContent = "Type one of your backup codes. Each code works once.";
});

$("start-again").addEventListener("click", (event) => {
  event.preventDefault();
  show("sign-in");
});

function openReset() {
  $("reset-note").textContent = "Type your email and we will send you a code.";
  $("reset-email").value = $("email").value.trim();
  $("reset-start").hidden = false;
  $("reset-finish").hidden = true;
  show("reset");
  $("reset-email").focus();
}

function backToLogin(note) {
  $("sign-in-note").textContent = note;
  show("sign-in");
  $("email").focus();
}

$("forgot").addEventListener("click", (event) => {
  event.preventDefault();
  openReset();
});

$("back-to-login").addEventListener("click", (event) => {
  event.preventDefault();
  backToLogin("Log in to your account.");
});

$("reset-start").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const email = $("reset-email").value.trim();
    await call("/api/password/reset-code", { email });
    $("reset-note").textContent =
      `If ${email} has an account, we sent a 6-digit code to it. It works for 10 minutes.`;
    form.hidden = true;
    $("reset-code").value = "";
    $("new-password").value = "";
    $("new-password-again").value = "";
    $("reset-finish").querySelector(".error").textContent = "";
    $("reset-finish").hidden = false;
    $("reset-code").focus();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("reset-finish").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const error = form.querySelector(".error");
  if ($("new-password").value !== $("new-password-again").value) {
    error.textContent = "The two passwords are not the same.";
    return;
  }
  busy(form, true);
  try {
    await call("/api/password/reset", {
      code: $("reset-code").value,
      password: $("new-password").value,
    });
    $("new-password").value = "";
    $("new-password-again").value = "";
    $("email").value = $("reset-email").value.trim();
    $("password").value = "";
    backToLogin("Your password is changed. Log in with the new one.");
  } catch (err) {
    error.textContent = err.message;
  } finally {
    busy(form, false);
  }
});

$("sign-out").addEventListener("click", async () => {
  await call("/api/logout", {});
  location.replace("/login");
});

document.querySelectorAll(".tabs button").forEach((tab) => {
  tab.addEventListener("click", () => openTab(tab.dataset.tab));
});

$("add-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const link = await call("/api/admin/links", {
      url: $("new-url").value,
      code: $("new-code").value,
    });
    $("new-url").value = "";
    $("new-code").value = "";
    $("links-note").textContent = `Added ${link.short_url}`;
    await loadLinks();
  } catch (error) {
    $("links-note").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("edit-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const link = await call(`/api/admin/links/${encodeURIComponent(editing)}`, {
      code: $("edit-code").value,
      url: $("edit-url").value,
      holder: $("edit-holder").value || null,
    }, "PUT");
    form.hidden = true;
    $("links-note").textContent = `Saved ${link.short_url}`;
    await loadLinks();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("edit-cancel").addEventListener("click", () => {
  $("edit-form").hidden = true;
});

$("invite-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  form.querySelector(".error").textContent = "";
  try {
    const data = await call("/api/admin/users", {
      email: $("invite-email").value,
      account_type: $("invite-type").value,
    });
    $("invite-email").value = "";
    $("users-note").textContent = data.email_sent
      ? `Invite sent to ${data.email}.`
      : `${data.email} was added, but the email could not be sent. Use Resend invite.`;
    await loadUsers();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

function openEmailCheck(newEmail, sentTo) {
  $("email-check-note").textContent = sentTo.toLowerCase() === myEmail.toLowerCase()
    ? `We sent a 6-digit code to your current address, ${sentTo}. It works for 10 minutes.`
    : `We sent a 6-digit code to ${sentTo}. Ask them for it to change their email to ${newEmail}. It works for 10 minutes.`;
  $("email-code").value = "";
  $("email-check").querySelector(".error").textContent = "";
  $("email-check").hidden = false;
  $("email-code").focus();
}

async function refreshMe() {
  myEmail = (await call("/api/me")).email;
  $("who").textContent = myEmail;
}

$("user-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const email = $("user-email").value.trim();
    const data = await call(`/api/admin/users/${encodeURIComponent(editingUser)}`, {
      email,
      account_type: $("user-type").value,
    }, "PUT");
    form.hidden = true;
    if (data.next === "code") {
      $("users-note").textContent = "";
      openEmailCheck(email, data.sent_to);
    } else {
      $("users-note").textContent = `Saved ${email}`;
    }
    await loadUsers();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("email-check").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  try {
    const data = await call("/api/admin/users/email-code", { code: $("email-code").value });
    form.hidden = true;
    $("users-note").textContent = `Saved ${data.email}`;
    await refreshMe();
    await loadUsers();
  } catch (error) {
    form.querySelector(".error").textContent = error.message;
  } finally {
    busy(form, false);
  }
});

$("email-check-cancel").addEventListener("click", () => {
  $("email-check").hidden = true;
});

$("user-cancel").addEventListener("click", () => {
  $("user-form").hidden = true;
});

let searchTimer;
$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadLinks, 250);
});

$("new-codes").addEventListener("click", async () => {
  if (!confirm("Make 10 new backup codes? Your old codes will stop working.")) return;
  const note = document.querySelector("#tab-security .note");
  try {
    const data = await call("/api/backup-codes", {});
    const list = $("codes");
    list.replaceChildren(...data.codes.map((code) => {
      const item = document.createElement("li");
      item.textContent = code;
      return item;
    }));
    list.hidden = false;
    note.textContent = "Save these codes in your password manager now. They are shown only once.";
  } catch (error) {
    note.textContent = error.message;
  }
});

$("forget").addEventListener("click", async () => {
  if (!confirm("Forget all trusted devices? Every device will need an email code next time.")) return;
  const note = document.querySelector("#tab-security .note");
  try {
    await call("/api/trusted-devices/forget", {});
    note.textContent = "All devices are forgotten. You stay logged in here.";
  } catch (error) {
    note.textContent = error.message;
  }
});

$("delete-start").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  busy(form, true);
  $("delete-error").textContent = "";
  try {
    const data = await call("/api/me/delete-code", { password: $("delete-password").value });
    form.hidden = true;
    $("delete-finish").hidden = false;
    $("delete-code").focus();
    document.querySelector("#tab-security .note").textContent =
      `We sent a code to ${data.email}. It works for 10 minutes.`;
  } catch (error) {
    $("delete-error").textContent = error.message;
  } finally {
    $("delete-password").value = "";
    busy(form, false);
  }
});

$("delete-finish").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!confirm("Delete your account? This cannot be undone.")) return;
  const form = event.target;
  busy(form, true);
  $("delete-error").textContent = "";
  try {
    await call("/api/me", { code: $("delete-code").value }, "DELETE");
    location.replace("/");
  } catch (error) {
    $("delete-error").textContent = error.message;
  } finally {
    $("delete-code").value = "";
    busy(form, false);
  }
});

openPanel();