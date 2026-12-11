const $ = (id) => document.getElementById(id);
const token = new URLSearchParams(location.hash.slice(1)).get("token") ?? "";

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Something went wrong.");
  }
  return data;
}

async function start() {
  try {
    const data = await post("/api/invite/check", { token });
    $("intro").textContent = `Set a password for ${data.email}.`;
    $("username").value = data.email;
    $("invite-form").hidden = false;
    $("password").focus();
  } catch (error) {
    $("intro").textContent = `${error.message}. Ask an admin to send a new invite.`;
  }
}

$("invite-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const error = form.querySelector(".error");
  if ($("password").value !== $("again").value) {
    error.textContent = "The passwords do not match.";
    return;
  }
  form.querySelector("button").disabled = true;
  try {
    await post("/api/invite/accept", { token, password: $("password").value });
    history.replaceState(null, "", location.pathname);
    form.hidden = true;
    $("intro").hidden = true;
    $("done").hidden = false;
  } catch (failure) {
    error.textContent = failure.message;
  } finally {
    form.querySelector("button").disabled = false;
  }
});

start();