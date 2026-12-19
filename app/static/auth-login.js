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

  document.querySelectorAll(".cred").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("#email").value = btn.dataset.email || "";
      $("#password").value = btn.dataset.password || "";
      $("#email").focus();
    });
  });

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#login-error");
    const btn = $("#login-btn");
    err.hidden = true;
    btn.disabled = true;
    btn.textContent = "Signing in…";
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("#email").value.trim(),
          password: $("#password").value,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || "Sign-in failed");
      body.landing_page = "overview";
      localStorage.setItem(SESSION_KEY, JSON.stringify(body));
      const next = new URLSearchParams(location.search).get("next") || "/";
      location.replace(next);
    } catch (ex) {
      err.textContent = ex.message || "Sign-in failed";
      err.hidden = false;
      btn.disabled = false;
      btn.textContent = "Sign in";
    }
  });
})();
