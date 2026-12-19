(() => {
  const SESSION_KEY = "aether_session";
  const existing = localStorage.getItem(SESSION_KEY);
  if (existing) {
    try {
      if (JSON.parse(existing)?.token) {
        location.replace("/");
        return;
      }
    } catch {
      localStorage.removeItem(SESSION_KEY);
    }
  }

  const $ = (sel) => document.querySelector(sel);

  $("#register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#register-error");
    const btn = $("#register-btn");
    err.hidden = true;
    btn.disabled = true;
    btn.textContent = "Creating account…";
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("#reg-name").value.trim(),
          email: $("#reg-email").value.trim(),
          role: $("#reg-role").value,
          org: $("#reg-org").value.trim(),
          password: $("#reg-password").value,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail = typeof body.detail === "string" ? body.detail : "Sign-up failed";
        throw new Error(detail);
      }
      body.landing_page = "overview";
      localStorage.setItem(SESSION_KEY, JSON.stringify(body));
      location.replace("/");
    } catch (ex) {
      err.textContent = ex.message || "Sign-up failed";
      err.hidden = false;
      btn.disabled = false;
      btn.textContent = "Sign up";
    }
  });
})();
