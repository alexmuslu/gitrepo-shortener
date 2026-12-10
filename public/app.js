const $ = (id) => document.getElementById(id);
const slots = [...$("slots").children];
slots.forEach((slot, i) => slot.style.setProperty("--i", i));

function show({ message = "", error = false, link = null }) {
  $("message").textContent = message;
  $("status").classList.toggle("error", error);
  $("result").hidden = !link;
  $("slots").classList.toggle("filled", Boolean(link));
  slots.forEach((slot, i) => (slot.textContent = link ? link.code[i] : ""));
  if (link) {
    $("link").href = link.short_url;
    $("link").textContent = link.short_url.replace(/^https?:\/\//, "");
    $("copy").textContent = "Copy link";
  }
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("submit").disabled = true;
  show({ message: "Checking GitHub…" });
  try {
    const response = await fetch("/api/links", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: $("url").value }),
    });
    const data = await response.json();
    if (response.ok) {
      show({ link: data });
    } else {
      const message = typeof data.detail === "string" ? data.detail : "That didn't work. Try again.";
      show({ message, error: true });
    }
  } catch {
    show({ message: "Something went wrong. Check your connection and try again.", error: true });
  } finally {
    $("submit").disabled = false;
  }
});

$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("link").href);
    $("copy").textContent = "Copied";
  } catch {
    getSelection().selectAllChildren($("link"));
  }
});