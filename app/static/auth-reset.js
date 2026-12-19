(() => {
  const $ = (sel) => document.querySelector(sel);
  const token = new URLSearchParams(location.search).get("token") || "";

  if (!token) {
    const err = $("#reset-error");
    err.textContent = "Missing reset token. Open the link from your email.";
    err.hidden = false;
    $("#reset-btn").disabled = true;
  }

  $("#reset-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#reset-error");
    const ok = $("#reset-ok");
    const btn = $("#reset-btn");
    err.hidden = true;
    ok.hidden = true;

    const password = $("#reset-password").value;
    const confirm = $("#reset-confirm").value;
    if (password !== confirm) {
      err.textContent = "Passwords do not match";
      err.hidden = false;
      return;
    }

    btn.disabled = true;
    btn.textContent = "Updating…";
    try {
      const res = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          new_password: password,
          confirm_password: confirm,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || "Could not reset password");
      ok.textContent = body.message || "Password updated.";
      ok.hidden = false;
      btn.textContent = "Done";
      setTimeout(() => location.replace("/login"), 1200);
    } catch (ex) {
      err.textContent = ex.message || "Could not reset password";
      err.hidden = false;
      btn.disabled = false;
      btn.textContent = "Update password";
    }
  });
})();
