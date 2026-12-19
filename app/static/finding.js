const money = (n) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(n || 0);

function authHeaders() {
  try {
    const session = JSON.parse(localStorage.getItem("aether_session") || "{}");
    if (session?.token) return { Authorization: `Bearer ${session.token}` };
  } catch {
    /* ignore */
  }
  return {};
}

async function loadFinding() {
  const headers = authHeaders();
  if (!headers.Authorization) {
    location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
    return;
  }
  const [fRes, oRes] = await Promise.all([
    fetch(`/api/findings/${FINDING_ID}`, { headers }),
    fetch(`/api/opportunities?limit=100`, { headers }),
  ]);
  if (fRes.status === 401 || oRes.status === 401) {
    location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
    return;
  }
  if (!fRes.ok) throw new Error("Finding not found");
  const f = await fRes.json();
  const opps = await oRes.json();

  const opp = opps.find((o) => o.finding_id === FINDING_ID);
  document.getElementById("f-title").textContent = f.title;
  document.getElementById("f-desc").textContent = f.description;
  document.getElementById("f-severity").textContent = f.severity;
  document.getElementById("f-severity").className = `pill sev ${f.severity}`;
  document.getElementById("f-waste").textContent = money(f.estimated_monthly_waste_usd);
  document.getElementById("f-provider").textContent = f.provider.toUpperCase();
  document.getElementById("f-category").textContent = f.category;
  document.getElementById("f-detected").textContent = new Date(f.detected_at).toLocaleString();
  document.getElementById("f-cli").textContent = f.remediation_cli || "—";
  document.getElementById("f-api").textContent = f.remediation_api || "—";
  document.getElementById("f-status").value = f.status;

  const checks = opp?.prechecks || [
    "Peer-review CLI before execution",
    "Record change ticket / approval",
    "Prefer reversible actions first",
  ];
  document.getElementById("f-prechecks").innerHTML = checks.map((c) => `<li>${c}</li>`).join("");
}

async function copyText(text, label) {
  await navigator.clipboard.writeText(text);
  const msg = document.getElementById("f-status-msg");
  if (msg) msg.textContent = `${label} copied`;
}

document.getElementById("btn-copy-cli")?.addEventListener("click", () => {
  copyText(document.getElementById("f-cli").textContent, "CLI");
});
document.getElementById("btn-copy-api")?.addEventListener("click", () => {
  copyText(document.getElementById("f-api").textContent, "API");
});

document.getElementById("btn-save-status")?.addEventListener("click", async () => {
  const headers = {
    ...authHeaders(),
    "Content-Type": "application/json",
  };
  const status = document.getElementById("f-status").value;
  const res = await fetch(`/api/findings/${FINDING_ID}`, {
    method: "PATCH",
    headers,
    body: JSON.stringify({ status }),
  });
  const msg = document.getElementById("f-status-msg");
  if (!res.ok) {
    if (msg) msg.textContent = "Update failed";
    return;
  }
  if (msg) msg.textContent = "Status saved";
});

loadFinding().catch((err) => {
  const root = document.getElementById("finding-root") || document.body;
  root.innerHTML = `<p>${err.message}</p>`;
});
