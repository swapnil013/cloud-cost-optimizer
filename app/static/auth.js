(() => {
  const SESSION_KEY = "aether_session";

  const existing = localStorage.getItem(SESSION_KEY);
  if (existing) {
    try {
      const parsed = JSON.parse(existing);
      if (parsed?.token) {
        location.replace("/");
        return;
      }
    } catch {
      localStorage.removeItem(SESSION_KEY);
    }
  }

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function showAuth(which) {
    $$(".auth-tab").forEach((t) => t.classList.toggle("is-active", t.dataset.auth === which));
    $$("[data-auth-panel]").forEach((p) => {
      const on = p.dataset.authPanel === which;
      if (on) p.removeAttribute("hidden");
      else p.setAttribute("hidden", "");
    });
  }

  $$(".auth-tab").forEach((tab) => {
    tab.addEventListener("click", () => showAuth(tab.dataset.auth));
  });

  document.querySelectorAll(".cred").forEach((el) => {
    el.addEventListener("click", () => {
      $("#email").value = el.dataset.email;
      $("#password").value = "aether2024";
      $("#login-error").hidden = true;
      showAuth("signin");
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
        const detail = typeof body.detail === "string" ? body.detail : "Registration failed";
        throw new Error(detail);
      }
      localStorage.setItem(SESSION_KEY, JSON.stringify(body));
      location.replace("/");
    } catch (ex) {
      err.textContent = ex.message || "Registration failed";
      err.hidden = false;
      btn.disabled = false;
      btn.textContent = "Create account";
    }
  });

  showAuth("signin");
})();
