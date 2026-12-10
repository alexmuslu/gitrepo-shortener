const $ = (id) => document.getElementById(id);
const screens = ["sign-in", "check", "panel"];
let useBackup = false;

function show(name) {
  for (const screen of screens) $(screen).hidden = screen !== name;
  document.querySelectorAll(".error").forEach((el) => (el.textContent = ""));
}

async function call(path, body) {
  const options = { method: body === undefined ? "GET" : "POST" };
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
}

async function openPanel() {
  try {
    const me = await call("/api/me");
    $("who").textContent = me.email;
    show("panel");
    openTab("links");
  } catch {
    show("sign-in");
  }
}

function openCheck(next) {
  useBackup = next === "backup_code";
  $("check-note").textContent = useBackup
    ? "We could not send the email. Use one of your backup codes."
    : `We sent a 6-digit code to ${$("email").value.trim()}. It works for 10 minutes.`;
  $("code-label").textContent = useBackup ? "Backup code" : "Sign-in code";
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

$("sign-out").addEventListener("click", async () => {
  await call("/api/logout", {});
  show("sign-in");
});

document.querySelectorAll(".tabs button").forEach((tab) => {
  tab.addEventListener("click", () => openTab(tab.dataset.tab));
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
    note.textContent = "All devices are forgotten. You stay signed in here.";
  } catch (error) {
    note.textContent = error.message;
  }
});

openPanel();