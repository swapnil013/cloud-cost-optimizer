(() => {
  const $ = (sel) => document.querySelector(sel);

  $("#forgot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#forgot-error");
    const ok = $("#forgot-ok");
    const btn = $("#forgot-btn");
    err.hidden = true;
    ok.hidden = true;
    btn.disabled = true;
    btn.textContent = "Sending…";
    try {
      const res = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: $("#forgot-email").value.trim() }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || "Could not send reset email");
      let msg = body.message || "Check your email for a reset link.";
      if (body.dev_reset_url) {
        msg += ` Demo link: ${body.dev_reset_url}`;
      }
      ok.textContent = msg;
      ok.hidden = false;
      btn.textContent = "Email sent";
    } catch (ex) {
      err.textContent = ex.message || "Could not send reset email";
      err.hidden = false;
      btn.disabled = false;
      btn.textContent = "Send reset email";
    }
  });
})();
