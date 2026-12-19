(() => {
  const SESSION_KEY = "aether_session";
  const PAGE_META = {
    overview: ["Overview", "Map of the FinOps workflow and estate scorecard"],
    import: ["Import data", "Load sample or real AWS/Azure billing and inventory"],
    recommendations: ["Recommendations", "Review waste findings and copy decommission CLI"],
    spend: ["Cost explorer", "Trends, budgets, and service spend from billing imports"],
    monitors: ["Alerts", "Anomalies, budget alerts, and audit history"],
    inventory: ["Resources", "Inventory rows that power idle and orphan detection"],
    accounts: ["Cloud accounts", "Provider accounts discovered from imports"],
    settings: ["Settings", "Profile, password, preferences, and detection thresholds"],
  };

  const money = (n, d = 0) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: d,
    }).format(Number(n) || 0);

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  let session = null;
  let opportunities = [];
  let resources = [];
  let cloudAccounts = [];
  let costBudgets = [];
  let costAnomalies = [];
  let costAlerts = [];
  let costSummary = null;
  let auditLogs = [];
  let portfolio = null;
  let workspaceConfig = null;
  let activeFindingId = null;
  let selectedFindingIds = new Set();

  const effortRank = { low: 0, medium: 1, high: 2 };
  const riskRank = { low: 0, medium: 1, high: 2, critical: 3 };

  function emptyList(msg) {
    return `<div class="list-item"><p>${escapeHtml(msg)}</p></div>`;
  }

  function isMobileNav() {
    return window.matchMedia("(max-width: 900px)").matches;
  }

  function setSidebarExpanded(expanded) {
    const shell = $("#shell");
    const btn = $("#btn-sidebar");
    const backdrop = $("#sidebar-backdrop");
    if (!shell) return;
    if (!isMobileNav()) {
      shell.classList.toggle("sidebar-collapsed", !expanded);
      shell.classList.remove("sidebar-open");
      if (backdrop) backdrop.hidden = true;
      if (btn) btn.setAttribute("aria-expanded", expanded ? "true" : "false");
      document.body.style.overflow = "";
      return;
    }
    shell.classList.toggle("sidebar-open", expanded);
    shell.classList.remove("sidebar-collapsed");
    if (backdrop) backdrop.hidden = !expanded;
    if (btn) btn.setAttribute("aria-expanded", expanded ? "true" : "false");
    document.body.style.overflow = expanded ? "hidden" : "";
  }

  async function downloadRunbookPack(ids) {
    const qs = ids?.length ? `?ids=${ids.join(",")}` : "";
    const res = await api(`/api/runbooks/download${qs}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = ids?.length ? "finops-selected-runbooks.zip" : "finops-runbook-pack.zip";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function loadSampleEstate(statusEl) {
    const el = statusEl || $("#load-samples-status") || $("#ingest-status");
    if (el) el.textContent = "Loading sample estate…";
    try {
      const result = await api("/api/workspace/load-samples", { method: "POST" });
      await refresh();
      if (el) el.textContent = result.message || "Sample estate loaded";
      showView("overview");
    } catch (err) {
      if (el) el.textContent = err.message;
      throw err;
    }
  }

  function loadSession() {
    try {
      return JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    } catch {
      return null;
    }
  }

  function clearSession() {
    localStorage.removeItem(SESSION_KEY);
    location.replace("/login");
  }

  function applyUserChrome(user) {
    session = { ...session, ...user };
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    $("#org-name").textContent = user.org;
    $("#org-id").textContent = user.org_id;
    $("#user-name").textContent = user.name;
    $("#user-role").textContent = user.role;
    $("#user-avatar").textContent = (user.name || "A")
      .split(" ")
      .map((p) => p[0])
      .join("")
      .slice(0, 2);
    $("#set-org").textContent = user.org;
    $("#set-org-id").textContent = user.org_id;
    if ($("#set-name")) $("#set-name").value = user.name || "";
    if ($("#set-email")) $("#set-email").value = user.email || "";
    if ($("#set-role-select")) $("#set-role-select").value = user.role || "FinOps Analyst";
    if ($("#notify-budget")) $("#notify-budget").checked = !!user.notify_budget;
    if ($("#notify-anomaly")) $("#notify-anomaly").checked = !!user.notify_anomaly;
    if ($("#notify-weekly")) $("#notify-weekly").checked = !!user.notify_weekly;
    if ($("#set-landing")) $("#set-landing").value = user.landing_page || "overview";
    if ($("#set-adoption")) $("#set-adoption").value = user.default_adoption_pct ?? 70;
    if ($("#set-tips")) $("#set-tips").checked = user.show_quick_tips !== false;
    if ($("#sim-pct") && user.default_adoption_pct) $("#sim-pct").value = user.default_adoption_pct;
    const tips = user.show_quick_tips !== false;
    if ($("#welcome-banner")) $("#welcome-banner").hidden = !tips;
    if ($("#feature-map")) $("#feature-map").hidden = !tips;
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (session?.token) headers.Authorization = `Bearer ${session.token}`;
    const res = await fetch(path, { ...options, headers });
    const ct = res.headers.get("content-type") || "";
    const isJson = ct.includes("application/json");
    if (!res.ok) {
      let msg = res.statusText;
      if (isJson) {
        const body = await res.json().catch(() => ({}));
        msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
      } else {
        msg = (await res.text()) || msg;
      }
      throw new Error(msg);
    }
    if (isJson) return res.json();
    return res;
  }

  function escapeHtml(s) {
    return String(s || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function showView(name) {
    const meta = PAGE_META[name] || PAGE_META.overview;
    $("#page-title").textContent = meta[0];
    const sub = $("#page-sub");
    if (sub) sub.textContent = meta[1];
    $$(".nav-item").forEach((t) => t.classList.toggle("is-active", t.dataset.view === name));
    $$(".view").forEach((v) => {
      const on = v.dataset.view === name;
      v.classList.toggle("is-active", on);
      if (on) v.removeAttribute("hidden");
      else v.setAttribute("hidden", "");
    });
    const showActions = name === "overview" || name === "recommendations" || name === "import";
    $("#page-actions").hidden = !showActions;
    closeUserMenu();
  }

  function showDrawerTab(name) {
    $$(".dtab").forEach((t) => t.classList.toggle("is-active", t.dataset.dtab === name));
    $$(".dtab-panel").forEach((p) => {
      const on = p.dataset.dtab === name;
      p.classList.toggle("is-active", on);
      if (on) p.removeAttribute("hidden");
      else p.setAttribute("hidden", "");
    });
  }

  function showSettingsTab(name) {
    $$(".settings-tab").forEach((t) => t.classList.toggle("is-active", t.dataset.settings === name));
    $$(".settings-panel").forEach((p) => {
      const on = p.dataset.settings === name;
      p.classList.toggle("is-active", on);
      if (on) p.removeAttribute("hidden");
      else p.setAttribute("hidden", "");
    });
  }

  function closeUserMenu() {
    const dd = $("#user-dropdown");
    if (!dd) return;
    dd.hidden = true;
    $("#user-menu-btn")?.setAttribute("aria-expanded", "false");
  }

  function bars(el, data, amber = false) {
    if (!el) return;
    const entries = Object.entries(data || {});
    if (!entries.length) {
      el.innerHTML = `<p class="status">No data yet. Open <button type="button" class="link js-goto-import">Import data</button> and load a sample file.</p>`;
      el.querySelector(".js-goto-import")?.addEventListener("click", () => showView("import"));
      return;
    }
    const max = Math.max(...entries.map(([, v]) => Number(v) || 0), 1);
    el.innerHTML = entries
      .map(([label, value]) => {
        const pct = Math.max(6, Math.round((Number(value) / max) * 100));
        const short = label.length > 18 ? `${label.slice(0, 16)}…` : label;
        return `<div class="bar-row">
          <span title="${escapeHtml(label)}">${escapeHtml(short)}</span>
          <div class="bar-track"><div class="bar-fill ${amber ? "amber" : ""}" data-w="${pct}%"></div></div>
          <em>${money(value)}</em>
        </div>`;
      })
      .join("");
    requestAnimationFrame(() => {
      el.querySelectorAll(".bar-fill").forEach((n) => {
        n.style.width = n.getAttribute("data-w");
      });
    });
  }

  function filteredOpportunities() {
    const provider = $("#f-provider")?.value || "";
    const category = $("#f-category")?.value || "";
    const effort = $("#f-effort")?.value || "";
    const q = ($("#f-search")?.value || "").trim().toLowerCase();
    const sort = $("#f-sort")?.value || "savings";
    let rows = [...opportunities];
    if (provider) rows = rows.filter((r) => r.provider === provider);
    if (category) rows = rows.filter((r) => r.category === category);
    if (effort) rows = rows.filter((r) => r.effort === effort);
    if (q) {
      rows = rows.filter((r) =>
        [r.title, r.resource_id, r.resource_name, r.region, r.category, r.finops_capability]
          .join(" ")
          .toLowerCase()
          .includes(q)
      );
    }
    if (sort === "effort") rows.sort((a, b) => (effortRank[a.effort] ?? 9) - (effortRank[b.effort] ?? 9));
    else if (sort === "risk") rows.sort((a, b) => (riskRank[b.risk] ?? 0) - (riskRank[a.risk] ?? 0));
    else rows.sort((a, b) => b.monthly_savings_usd - a.monthly_savings_usd);
    return rows;
  }

  function renderRecommendations() {
    const rows = filteredOpportunities();
    const body = $("#reco-rows");
    if (!body) return;
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="8">No open recommendations. Import sample inventory from Import data, then Run detection.</td></tr>`;
      return;
    }
    body.innerHTML = rows
      .map(
        (o) => `<tr data-open="${o.finding_id}">
        <td><strong>${escapeHtml(o.title)}</strong><div class="meta">${escapeHtml(o.resource_id || o.resource_name || "")} · ${escapeHtml(o.region || "n/a")}</div></td>
        <td><span class="pill ${o.provider}">${o.provider.toUpperCase()}</span></td>
        <td>${escapeHtml(o.category.replaceAll("_", " "))}</td>
        <td><span class="pill ${o.effort}">${o.effort}</span></td>
        <td><span class="pill ${o.risk}">${o.risk}</span></td>
        <td>${money(o.monthly_savings_usd)}</td>
        <td>${money(o.annual_savings_usd)}</td>
        <td><button type="button" class="btn btn-primary" data-open="${o.finding_id}">Review</button></td>
      </tr>`
      )
      .join("");
    body.querySelectorAll("[data-open]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        openDrawer(Number(el.dataset.open || el.closest("[data-open]")?.dataset.open));
      });
    });
  }

  function renderTopRecos() {
    const top = [...opportunities].sort((a, b) => b.monthly_savings_usd - a.monthly_savings_usd).slice(0, 5);
    const el = $("#top-recos");
    if (!el) return;
    if (!top.length) {
      el.innerHTML = `<div class="list-item"><p>No findings yet. Import a sample inventory file to generate recommendations.</p></div>`;
      return;
    }
    el.innerHTML = top
      .map(
        (o) => `<div class="list-item">
        <strong>${escapeHtml(o.title)}</strong>
        <p>${escapeHtml(o.finops_capability)} · ${o.provider.toUpperCase()}</p>
        <div class="meta">${o.effort} effort · ${o.risk} risk · ${money(o.monthly_savings_usd)}/mo</div>
        <button type="button" class="link" data-open="${o.finding_id}" style="margin-top:0.35rem">Review finding</button>
      </div>`
      )
      .join("");
    el.querySelectorAll("[data-open]").forEach((btn) => {
      btn.addEventListener("click", () => openDrawer(Number(btn.dataset.open)));
    });
  }

  function fillUniqueOptions(selectEl, values, allLabel) {
    if (!selectEl) return;
    const current = selectEl.value;
    const opts = [...new Set(values.filter(Boolean))].sort((a, b) =>
      String(a).localeCompare(String(b))
    );
    selectEl.innerHTML =
      `<option value="">${escapeHtml(allLabel)}</option>` +
      opts.map((v) => `<option value="${escapeHtml(String(v))}">${escapeHtml(String(v))}</option>`).join("");
    if (opts.map(String).includes(String(current)) || current === "") selectEl.value = current;
  }

  function renderInventory() {
    const body = $("#inv-rows");
    if (!body) return;
    fillUniqueOptions($("#inv-type"), resources.map((r) => r.resource_type), "All types");
    fillUniqueOptions(
      $("#inv-region"),
      resources.map((r) => r.region).filter((r) => r && r !== "n/a"),
      "All regions"
    );
    const q = ($("#inv-q")?.value || "").trim().toLowerCase();
    const provider = $("#inv-provider")?.value || "";
    const type = $("#inv-type")?.value || "";
    const region = $("#inv-region")?.value || "";
    const sort = $("#inv-sort")?.value || "cost_desc";
    let rows = [...resources];
    if (provider) rows = rows.filter((r) => r.provider === provider);
    if (type) rows = rows.filter((r) => r.resource_type === type);
    if (region) rows = rows.filter((r) => r.region === region);
    if (q) {
      rows = rows.filter(
        (r) =>
          (r.name || "").toLowerCase().includes(q) ||
          (r.resource_id || "").toLowerCase().includes(q) ||
          (r.instance_type || "").toLowerCase().includes(q) ||
          (r.resource_type || "").toLowerCase().includes(q)
      );
    }
    if (sort === "cost_asc") rows.sort((a, b) => (a.monthly_cost_usd || 0) - (b.monthly_cost_usd || 0));
    else if (sort === "name") rows.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    else if (sort === "cpu") rows.sort((a, b) => (b.cpu_avg_7d ?? -1) - (a.cpu_avg_7d ?? -1));
    else if (sort === "type")
      rows.sort((a, b) => String(a.resource_type || "").localeCompare(String(b.resource_type || "")));
    else rows.sort((a, b) => (b.monthly_cost_usd || 0) - (a.monthly_cost_usd || 0));
    const meta = $("#inv-filter-meta");
    if (meta) {
      meta.textContent = resources.length
        ? `Showing ${rows.length} of ${resources.length} resources`
        : "No resources in this workspace yet";
    }
    if (!resources.length) {
      body.innerHTML = `<tr><td colspan="7">No resources yet. Import inventory or load the sample estate.</td></tr>`;
      return;
    }
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="7">No resources match these filters.</td></tr>`;
      return;
    }
    body.innerHTML = rows
      .map(
        (r) => `<tr>
        <td><strong>${escapeHtml(r.name || r.resource_id)}</strong><div class="meta">${escapeHtml(r.resource_id)}</div></td>
        <td>${escapeHtml(r.resource_type)}</td>
        <td><span class="pill ${r.provider}">${r.provider.toUpperCase()}</span></td>
        <td>${escapeHtml(r.instance_type || (r.storage_gb != null ? `${r.storage_gb} GB` : "—"))}</td>
        <td>${r.cpu_avg_7d != null ? Number(r.cpu_avg_7d).toFixed(1) : "—"}</td>
        <td>${escapeHtml(r.region || "—")}</td>
        <td>${money(r.monthly_cost_usd)}</td>
      </tr>`
      )
      .join("");
  }

  function renderAccounts() {
    const body = $("#account-rows");
    if (!body) return;
    const accounts = cloudAccounts;
    const q = ($("#acct-q")?.value || "").trim().toLowerCase();
    const provider = $("#acct-provider")?.value || "";
    const sort = $("#acct-sort")?.value || "name";
    let rows = [...accounts];
    if (provider) rows = rows.filter((a) => a.provider === provider);
    if (q) {
      rows = rows.filter(
        (a) =>
          (a.name || "").toLowerCase().includes(q) ||
          (a.account_id || "").toLowerCase().includes(q)
      );
    }
    if (sort === "provider") rows.sort((a, b) => String(a.provider).localeCompare(String(b.provider)));
    else if (sort === "newest") rows.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    else if (sort === "oldest") rows.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
    else rows.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    const meta = $("#acct-filter-meta");
    if (meta) {
      meta.textContent = accounts.length
        ? `Showing ${rows.length} of ${accounts.length} accounts`
        : "No cloud accounts yet";
    }
    if (!accounts.length) {
      body.innerHTML = `<tr><td colspan="4">No accounts yet — import billing or load the sample estate.</td></tr>`;
      return;
    }
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="4">No accounts match these filters.</td></tr>`;
      return;
    }
    body.innerHTML = rows
      .map(
        (a) => `<tr>
        <td><strong>${escapeHtml(a.name)}</strong></td>
        <td><span class="pill ${a.provider}">${a.provider.toUpperCase()}</span></td>
        <td><code>${escapeHtml(a.account_id)}</code></td>
        <td>${new Date(a.created_at).toLocaleDateString()}</td>
      </tr>`
      )
      .join("");
  }

  function renderCosts() {
    const summary = costSummary || {};
    const provider = $("#c-provider")?.value || "";
    const serviceSort = $("#c-service-sort")?.value || "spend_desc";
    const budgetFilter = $("#c-budget")?.value || "";
    const q = ($("#c-search")?.value || "").trim().toLowerCase();

    let services = Object.entries(summary.cost_by_service || {});
    if (q) services = services.filter(([name]) => name.toLowerCase().includes(q));
    if (serviceSort === "spend_asc") services.sort((a, b) => a[1] - b[1]);
    else if (serviceSort === "name") services.sort((a, b) => a[0].localeCompare(b[0]));
    else services.sort((a, b) => b[1] - a[1]);

    bars($("#bars-trend"), Object.fromEntries((summary.cost_trend || []).map((p) => [p.period, p.cost_usd])));
    bars($("#bars-service"), Object.fromEntries(services.slice(0, 12)));

    let budgets = [...costBudgets];
    if (provider) budgets = budgets.filter((b) => !b.provider || b.provider === provider);
    if (budgetFilter === "alert") budgets = budgets.filter((b) => b.alert);
    if (budgetFilter === "ok") budgets = budgets.filter((b) => !b.alert);
    if (q) budgets = budgets.filter((b) => (b.name || "").toLowerCase().includes(q));

    if ($("#budget-list")) {
      $("#budget-list").innerHTML = budgets.length
        ? budgets
            .map(
              (b) => `<div class="list-item ${b.alert ? "alert" : ""}">
            <strong>${escapeHtml(b.name)}</strong>
            <p>${b.provider ? b.provider.toUpperCase() : "All clouds"} · monthly limit ${money(b.monthly_limit_usd)}</p>
            <div class="meta">burn ${b.burn_pct}% · spend ${money(b.spend_mtd_usd)}${b.alert ? " · over threshold" : ""}</div>
          </div>`
            )
            .join("")
        : emptyList(costBudgets.length ? "No budgets match these filters." : "No budgets configured in this demo seed.");
    }

    let anomalies = [...costAnomalies];
    let alerts = [...costAlerts];
    if (provider) {
      anomalies = anomalies.filter((a) => (a.message || "").toLowerCase().includes(provider));
      alerts = alerts.filter((a) => (a.title || "").toLowerCase().includes(provider));
    }
    if (q) {
      anomalies = anomalies.filter(
        (a) => (a.message || "").toLowerCase().includes(q) || (a.kind || "").toLowerCase().includes(q)
      );
      alerts = alerts.filter(
        (a) => (a.title || "").toLowerCase().includes(q) || (a.kind || "").toLowerCase().includes(q)
      );
    }

    if ($("#anomaly-list")) {
      $("#anomaly-list").innerHTML = anomalies.length
        ? anomalies
            .map(
              (a) => `<div class="list-item">
            <strong>${escapeHtml(a.kind)}</strong>
            <p>${escapeHtml(a.message)}</p>
            <div class="meta">${escapeHtml(a.severity)} · ${a.delta_pct}%</div>
          </div>`
            )
            .join("")
        : emptyList(
            costAnomalies.length
              ? "No anomalies match these filters."
              : "No MoM anomalies. Import multi-month billing CSV to enable trend checks."
          );
    }
    if ($("#alert-list")) {
      $("#alert-list").innerHTML = alerts.length
        ? alerts
            .slice(0, 12)
            .map(
              (a) => `<div class="list-item">
            <strong>${escapeHtml(a.title)}</strong>
            <p>${escapeHtml(a.kind)} · ${escapeHtml(a.delivery_status)}</p>
            <div class="meta">${escapeHtml(a.severity)} · ${new Date(a.created_at).toLocaleString()}</div>
          </div>`
            )
            .join("")
        : emptyList(costAlerts.length ? "No alerts match these filters." : "No alerts yet. Use Sweep alerts after detection.");
    }

    const meta = $("#cost-filter-meta");
    if (meta) {
      const cloudLabel = provider ? provider.toUpperCase() : "all clouds";
      meta.textContent = `Viewing ${cloudLabel} · ${services.length} services · ${budgets.length} budgets`;
    }
  }

  function renderAlerts() {
    renderCosts();
  }

  function renderSavingsPlan() {
    const weekEl = $("#plan-week");
    const monthEl = $("#plan-month");
    if (!weekEl || !monthEl) return;
    const open = opportunities.filter((o) => o.status === "open" || !o.status);
    const week = [...open]
      .filter((o) => o.effort === "low")
      .sort((a, b) => b.monthly_savings_usd - a.monthly_savings_usd)
      .slice(0, 4);
    const weekIds = new Set(week.map((o) => o.finding_id));
    const month = [...open]
      .filter((o) => !weekIds.has(o.finding_id))
      .sort((a, b) => b.monthly_savings_usd - a.monthly_savings_usd)
      .slice(0, 4);
    const row = (o) => `<button type="button" class="plan-item" data-open="${o.finding_id}">
        <div>
          <strong>${escapeHtml(o.title)}</strong>
          <p>${o.provider.toUpperCase()} · ${escapeHtml(o.effort)} effort · ${escapeHtml(o.status || "open")}</p>
        </div>
        <span class="plan-save">${money(o.monthly_savings_usd)}/mo</span>
      </button>`;
    weekEl.innerHTML = week.length
      ? week.map(row).join("")
      : `<p class="status">No low-effort open findings. Scan after import or review Waste.</p>`;
    monthEl.innerHTML = month.length
      ? month.map(row).join("")
      : `<p class="status">Queue is empty or already covered in this week.</p>`;
    [...weekEl.querySelectorAll("[data-open]"), ...monthEl.querySelectorAll("[data-open]")].forEach((btn) => {
      btn.addEventListener("click", () => openDrawer(Number(btn.dataset.open)));
    });
    const exportWeek = $("#btn-export-week");
    if (exportWeek) {
      exportWeek.disabled = week.length === 0;
      exportWeek.dataset.ids = week.map((o) => o.finding_id).join(",");
    }
  }

  function updateWorkspaceVisibility() {
    const empty = $("#empty-workspace");
    const populated = $("#populated-workspace");
    const hasData = (resources && resources.length > 0) || (opportunities && opportunities.length > 0);
    if (empty) empty.hidden = hasData;
    if (populated) populated.hidden = !hasData;
  }

  function renderSamples() {
    const el = $("#sample-grid");
    if (!el) return;
    const files = workspaceConfig?.sample_files || [];
    if (!files.length) {
      el.innerHTML = `<p class="status">Sample catalog unavailable.</p>`;
      return;
    }
    el.innerHTML = files
      .map(
        (f) => `<article class="sample-card">
        <div class="sample-card-h">
          <span class="pill ${f.provider}">${f.provider.toUpperCase()}</span>
          <span class="hint">${escapeHtml(f.kind)}</span>
        </div>
        <strong>${escapeHtml(f.name)}</strong>
        <p>${escapeHtml(f.description)}</p>
        <div class="sample-actions">
          <a class="btn" href="${escapeHtml(f.download_url)}" download>Download</a>
          <button type="button" class="btn btn-primary" data-sample="${escapeHtml(f.name)}" data-provider="${escapeHtml(f.provider)}">Import this sample</button>
        </div>
      </article>`
      )
      .join("");
    el.querySelectorAll("[data-sample]").forEach((btn) => {
      btn.addEventListener("click", () => importSample(btn.dataset.sample, btn.dataset.provider, btn));
    });
  }

  async function importSample(filename, provider, btn) {
    const status = $("#ingest-status");
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Importing…";
    status.textContent = `Downloading ${filename}…`;
    try {
      const res = await fetch(`/api/samples/${filename}`);
      if (!res.ok) throw new Error("Could not download sample");
      const blob = await res.blob();
      const file = new File([blob], filename, { type: blob.type || "application/octet-stream" });
      const fd = new FormData();
      fd.append("provider", provider);
      fd.append("file", file);
      const job = await api("/api/ingest", { method: "POST", body: fd });
      await api("/api/scan", { method: "POST" });
      await refresh();
      status.textContent = `${job.message || "Imported"} · detection complete — open Recommendations`;
      showView("recommendations");
    } catch (err) {
      status.textContent = err.message;
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  }

  function renderPortfolio() {
    if (!portfolio) return;
    $("#p-monthly").textContent = money(portfolio.recoverable_monthly_usd);
    $("#p-annual").textContent = money(portfolio.recoverable_annual_usd);
    $("#p-open").textContent = portfolio.open_opportunities;
    $("#p-quick").textContent = portfolio.quick_wins;
    $("#p-risk").textContent = portfolio.high_risk;
    $("#badge-open").textContent = portfolio.open_opportunities;
    bars($("#bars-capability"), portfolio.by_capability || {});
  }

  function renderThresholds() {
    if (!workspaceConfig) return;
    $("#th-idle").textContent = `${workspaceConfig.idle_cpu_threshold_pct}%`;
    $("#th-right").textContent = `${workspaceConfig.rightsizing_cpu_threshold_pct}%`;
    $("#th-days").textContent = String(workspaceConfig.idle_days_threshold);
    $("#th-disk").textContent = String(workspaceConfig.unattached_disk_min_age_days);
    $("#th-snap").textContent = `${workspaceConfig.snapshot_max_age_days}d`;
    $("#th-anom").textContent = `${workspaceConfig.anomaly_spike_pct}%`;
  }

  function renderActivity(findingId) {
    const items = auditLogs.filter(
      (a) => a.entity_type === "finding" && String(a.entity_id) === String(findingId)
    );
    const el = $("#d-activity");
    if (!items.length) {
      el.innerHTML = `<div class="list-item"><p>No workflow activity yet. Save a status to create an audit entry.</p></div>`;
      return;
    }
    el.innerHTML = items
      .map(
        (a) => `<div class="list-item">
        <strong>${escapeHtml(a.action)}</strong>
        <p>${escapeHtml(a.detail || "—")}</p>
        <div class="meta">${escapeHtml(a.actor)} · ${new Date(a.created_at).toLocaleString()}</div>
      </div>`
      )
      .join("");
  }

  async function openDrawer(findingId) {
    if (!findingId) return;
    activeFindingId = findingId;
    showDrawerTab("overview");
    const opp = opportunities.find((o) => o.finding_id === findingId);
    let finding;
    try {
      finding = await api(`/api/findings/${findingId}`);
    } catch (err) {
      $("#sync").textContent = err.message;
      return;
    }
    $("#d-title").textContent = finding.title;
    $("#d-meta").textContent = `${finding.provider.toUpperCase()} · ${finding.category.replaceAll("_", " ")} · ${finding.severity}`;
    $("#d-desc").textContent = finding.description;
    $("#d-monthly").textContent = money(finding.estimated_monthly_waste_usd);
    $("#d-annual").textContent = money(finding.estimated_monthly_waste_usd * 12);
    $("#d-effort").textContent = opp?.effort || "—";
    $("#d-risk").textContent = opp?.risk || "—";
    $("#d-cli").textContent = finding.remediation_cli || "No CLI generated";
    $("#d-api").textContent = finding.remediation_api || "No API snippet";
    $("#d-status").value = finding.status;
    $("#d-prechecks").innerHTML = (opp?.prechecks || [
      "Peer review before execute",
      "Record change ticket",
      "Confirm no active dependency",
    ])
      .map((c) => `<li>${escapeHtml(c)}</li>`)
      .join("");
    $("#d-facts").innerHTML = `
      <span><span>FinOps capability</span><b>${escapeHtml(opp?.finops_capability || "Reduce")}</b></span>
      <span><span>Owner</span><b>${escapeHtml(finding.owner || opp?.owner || "unassigned")}</b></span>
      <span><span>Resource</span><b>${escapeHtml(opp?.resource_id || opp?.resource_name || "—")}</b></span>
      <span><span>Region</span><b>${escapeHtml(opp?.region || "n/a")}</b></span>
      <span><span>Status</span><b>${escapeHtml(finding.status)}</b></span>
    `;
    $("#d-status-msg").textContent = "";
    renderActivity(findingId);
    $("#drawer").hidden = false;
    $("#drawer-backdrop").hidden = false;
  }

  function closeDrawer() {
    $("#drawer").hidden = true;
    $("#drawer-backdrop").hidden = true;
    activeFindingId = null;
  }

  async function runSimulator() {
    if (!$("#sim-pct")) return;
    const pct = Number($("#sim-pct").value);
    $("#sim-label").textContent = `${pct}%`;
    try {
      const sim = await api("/api/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ adoption_pct: pct }),
      });
      $("#sim-mo").textContent = money(sim.projected_monthly_savings_usd);
      $("#sim-yr").textContent = money(sim.projected_annual_savings_usd);
      $("#sim-notes").innerHTML = (sim.assumptions || [])
        .slice(0, 3)
        .map((a) => `<li>${escapeHtml(a)}</li>`)
        .join("");
    } catch {
      /* ignore */
    }
  }

  async function refresh() {
    $("#sync").textContent = "Syncing…";
    const [summary, port, opps, budgets, anomalies, res, report, audit, alerts, accounts, config] =
      await Promise.all([
        api("/api/summary"),
        api("/api/opportunities/portfolio"),
        api("/api/opportunities?limit=100"),
        api("/api/budgets"),
        api("/api/anomalies"),
        api("/api/resources"),
        api("/api/report"),
        api("/api/audit"),
        api("/api/alerts"),
        api("/api/accounts"),
        api("/api/workspace/config"),
      ]);

    opportunities = opps;
    resources = res;
    portfolio = port;
    auditLogs = audit;
    workspaceConfig = config;
    cloudAccounts = accounts;
    costBudgets = budgets;
    costAnomalies = anomalies;
    costAlerts = alerts;
    costSummary = summary;

    updateWorkspaceVisibility();

    $("#k-spend").textContent = money(summary.total_monthly_cost_usd);
    $("#k-period").textContent = summary.latest_period
      ? `Billing period ${summary.latest_period}`
      : "No billing period yet — import a CSV";
    $("#period-chip").textContent = summary.latest_period
      ? `Billing period ${summary.latest_period}`
      : "Billing period —";
    $("#hint-period").textContent = summary.latest_period ? `Period ${summary.latest_period}` : "Latest period";
    $("#k-waste").textContent = money(summary.estimated_waste_usd);
    const pct =
      summary.total_monthly_cost_usd > 0
        ? ((summary.estimated_waste_usd / summary.total_monthly_cost_usd) * 100).toFixed(1)
        : "0";
    $("#k-waste-pct").textContent = `${pct}% of period spend · open findings`;
    $("#k-open").textContent = port.open_opportunities;
    $("#k-critical").textContent = `${summary.finops_score?.open_critical ?? 0} critical severity`;
    $("#k-annual").textContent = money(port.recoverable_annual_usd);
    $("#k-quick").textContent = port.quick_wins;

    $("#pulse-headline").textContent = report.headline;
    $("#pulse-narrative").textContent = report.narrative;
    $(".grade-letter").textContent = report.score?.grade || "—";
    if ($("#welcome-title")) {
      $("#welcome-title").textContent = `Hi ${session?.name?.split(" ")[0] || "there"} — here is what each area does`;
    }

    bars($("#bars-provider"), summary.cost_by_provider);
    bars($("#bars-waste"), summary.waste_by_category, true);
    bars($("#bars-trend"), Object.fromEntries((summary.cost_trend || []).map((p) => [p.period, p.cost_usd])));
    bars($("#bars-service"), summary.cost_by_service);

    $("#audit-list").innerHTML = audit.length
      ? audit
          .slice(0, 12)
          .map(
            (a) => `<div class="list-item">
          <strong>${escapeHtml(a.action)}</strong>
          <p>${escapeHtml(a.detail || "—")}</p>
          <div class="meta">${escapeHtml(a.actor)} · ${new Date(a.created_at).toLocaleString()}</div>
        </div>`
          )
          .join("")
      : `<div class="list-item"><p>No audit events yet.</p></div>`;

    renderAccounts();
    renderPortfolio();
    renderTopRecos();
    renderRecommendations();
    renderInventory();
    renderSamples();
    renderThresholds();
    renderSavingsPlan();
    renderCosts();
    await runSimulator();
    $("#sync").textContent = `Synced ${new Date().toLocaleTimeString()}`;
  }

  function wireEvents() {
    $$(".nav-item").forEach((tab) => {
      tab.addEventListener("click", () => {
        showView(tab.dataset.view);
        if (isMobileNav()) setSidebarExpanded(false);
      });
    });
    document.body.addEventListener("click", (e) => {
      const goto = e.target.closest("[data-goto]");
      if (goto) {
        e.preventDefault();
        showView(goto.dataset.goto);
      }
    });
    $$(".dtab").forEach((tab) => tab.addEventListener("click", () => showDrawerTab(tab.dataset.dtab)));

    $("#btn-sidebar")?.addEventListener("click", () => {
      if (isMobileNav()) setSidebarExpanded(!$("#shell")?.classList.contains("sidebar-open"));
      else setSidebarExpanded($("#shell")?.classList.contains("sidebar-collapsed"));
    });
    $("#sidebar-backdrop")?.addEventListener("click", () => setSidebarExpanded(false));

    $("#btn-load-samples")?.addEventListener("click", async () => {
      try {
        await loadSampleEstate($("#load-samples-status"));
      } catch {
        /* status already set */
      }
    });
    $("#btn-load-samples-data")?.addEventListener("click", async () => {
      try {
        await loadSampleEstate($("#ingest-status"));
      } catch {
        /* status already set */
      }
    });
    $("#btn-next-review")?.addEventListener("click", () => {
      const top = opportunities.find((o) => o.status === "open") || opportunities[0];
      if (top) openDrawer(top.finding_id);
      else showView("recommendations");
    });

    $("#user-menu-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      const dd = $("#user-dropdown");
      const open = dd.hidden;
      dd.hidden = !open;
      $("#user-menu-btn").setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest("#user-menu")) closeUserMenu();
    });
    $("#btn-logout").addEventListener("click", clearSession);

    $("#btn-scan").addEventListener("click", async () => {
      $("#btn-scan").disabled = true;
      $("#btn-scan").textContent = "Detecting…";
      try {
        await api("/api/scan?clear_open=true", { method: "POST" });
        await refresh();
        showView("recommendations");
      } catch (e) {
        $("#sync").textContent = e.message;
      } finally {
        $("#btn-scan").disabled = false;
        $("#btn-scan").textContent = "Scan";
      }
    });

    $("#btn-export-cli")?.addEventListener("click", async () => {
      const btn = $("#btn-export-cli");
      const prev = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Preparing…";
      try {
        await downloadRunbookPack();
        $("#sync").textContent = "CLI pack downloaded";
      } catch (e) {
        $("#sync").textContent = e.message;
      } finally {
        btn.disabled = false;
        btn.textContent = prev;
      }
    });

    $("#btn-export-week")?.addEventListener("click", async () => {
      const btn = $("#btn-export-week");
      const ids = (btn?.dataset.ids || "")
        .split(",")
        .map((x) => Number(x))
        .filter(Boolean);
      if (!ids.length) return;
      const prev = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Preparing…";
      try {
        await downloadRunbookPack(ids);
        $("#sync").textContent = `Week plan CLI (${ids.length}) downloaded`;
      } catch (e) {
        $("#sync").textContent = e.message;
      } finally {
        btn.disabled = false;
        btn.textContent = prev;
      }
    });

    $("#bulk-all")?.addEventListener("change", () => {
      const rows = filteredOpportunities();
      if ($("#bulk-all").checked) rows.forEach((r) => selectedFindingIds.add(r.finding_id));
      else rows.forEach((r) => selectedFindingIds.delete(r.finding_id));
      renderRecommendations();
    });

    $("#btn-bulk-ack")?.addEventListener("click", async () => {
      const ids = [...selectedFindingIds];
      if (!ids.length) return;
      try {
        const result = await api(`/api/findings/bulk-acknowledge?ids=${ids.join(",")}`, {
          method: "POST",
        });
        selectedFindingIds.clear();
        await refresh();
        $("#sync").textContent = `Acknowledged ${result.updated || ids.length} findings`;
      } catch (e) {
        $("#sync").textContent = e.message;
      }
    });

    $("#btn-bulk-export")?.addEventListener("click", async () => {
      const ids = [...selectedFindingIds];
      if (!ids.length) return;
      try {
        await downloadRunbookPack(ids);
        $("#sync").textContent = `Selected CLI pack (${ids.length}) downloaded`;
      } catch (e) {
        $("#sync").textContent = e.message;
      }
    });

    $("#btn-alert-sweep")?.addEventListener("click", async () => {
      try {
        await api("/api/alerts/sweep", { method: "POST" });
        await refresh();
      } catch (e) {
        $("#sync").textContent = e.message;
      }
    });

    ["f-provider", "f-category", "f-status", "f-effort", "f-sort"].forEach((id) => {
      $(`#${id}`)?.addEventListener("change", renderRecommendations);
    });
    $("#f-search")?.addEventListener("input", renderRecommendations);

    ["inv-q", "inv-provider", "inv-type", "inv-region", "inv-sort"].forEach((id) => {
      $(`#${id}`)?.addEventListener("input", renderInventory);
      $(`#${id}`)?.addEventListener("change", renderInventory);
    });
    ["acct-q", "acct-provider", "acct-sort"].forEach((id) => {
      $(`#${id}`)?.addEventListener("input", renderAccounts);
      $(`#${id}`)?.addEventListener("change", renderAccounts);
    });
    ["c-provider", "c-service-sort", "c-budget", "c-search"].forEach((id) => {
      $(`#${id}`)?.addEventListener("input", renderCosts);
      $(`#${id}`)?.addEventListener("change", renderCosts);
    });
    ["a-sev", "a-kind", "a-search"].forEach((id) => {
      $(`#${id}`)?.addEventListener("input", renderAlerts);
      $(`#${id}`)?.addEventListener("change", renderAlerts);
    });
    $("#sim-pct")?.addEventListener("input", runSimulator);

    $("#ingest-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("#ingest-status");
      status.textContent = "Uploading…";
      try {
        const job = await api("/api/ingest", { method: "POST", body: new FormData(e.currentTarget) });
        await api("/api/scan", { method: "POST" });
        await refresh();
        e.currentTarget.reset();
        status.textContent = `${job.message} · detection finished — review Recommendations`;
        showView("recommendations");
      } catch (err) {
        status.textContent = err.message;
      }
    });

    $("#drawer-close").addEventListener("click", closeDrawer);
    $("#drawer-backdrop").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeDrawer();
        closeUserMenu();
      }
    });

    $("#btn-copy-cli").addEventListener("click", async () => {
      await navigator.clipboard.writeText($("#d-cli").textContent);
      $("#d-status-msg").textContent = "CLI copied to clipboard";
      showDrawerTab("workflow");
    });
    $("#btn-copy-api").addEventListener("click", async () => {
      await navigator.clipboard.writeText($("#d-api").textContent);
      $("#d-status-msg").textContent = "API snippet copied";
      showDrawerTab("workflow");
    });
    $("#btn-status").addEventListener("click", async () => {
      if (!activeFindingId) return;
      const status = $("#d-status").value;
      await api(`/api/findings/${activeFindingId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      $("#d-status-msg").textContent = `Marked ${status}`;
      await refresh();
      renderActivity(activeFindingId);
    });

    $("#profile-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("#profile-status");
      status.textContent = "Saving…";
      try {
        const updated = await api("/api/auth/profile", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: $("#set-name").value.trim(), role: $("#set-role-select").value }),
        });
        applyUserChrome(updated);
        status.textContent = "Profile saved";
      } catch (err) {
        status.textContent = err.message;
      }
    });

    $("#password-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("#password-status");
      status.textContent = "Updating…";
      try {
        const body = await api("/api/auth/password", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            current_password: $("#pw-current").value,
            new_password: $("#pw-new").value,
            confirm_password: $("#pw-confirm").value,
          }),
        });
        status.textContent = body.message || "Password updated";
        e.currentTarget.reset();
      } catch (err) {
        status.textContent = err.message;
      }
    });

    $("#prefs-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("#prefs-status");
      status.textContent = "Saving…";
      try {
        const updated = await api("/api/auth/profile", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            landing_page: $("#set-landing").value,
            default_adoption_pct: Number($("#set-adoption").value),
            show_quick_tips: $("#set-tips").checked,
          }),
        });
        applyUserChrome(updated);
        status.textContent = "Preferences saved";
        await runSimulator();
      } catch (err) {
        status.textContent = err.message;
      }
    });

    $("#notify-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("#notify-status");
      status.textContent = "Saving…";
      try {
        const updated = await api("/api/auth/profile", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            notify_budget: $("#notify-budget").checked,
            notify_anomaly: $("#notify-anomaly").checked,
            notify_weekly: $("#notify-weekly").checked,
          }),
        });
        applyUserChrome(updated);
        status.textContent = "Notification preferences saved";
      } catch (err) {
        status.textContent = err.message;
      }
    });
  }

  async function boot() {
    session = loadSession();
    if (!session?.token) {
      location.replace(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
      return;
    }
    try {
      const me = await api("/api/auth/me");
      session = { ...session, ...me };
      localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    } catch {
      clearSession();
      return;
    }

    applyUserChrome(session);
    $("#gate").hidden = true;
    $("#shell").hidden = false;
    wireEvents();
    await refresh();

    const params = new URLSearchParams(location.search);
    const openId = Number(params.get("open") || 0);
    const landing = openId
      ? "recommendations"
      : session.landing_page && PAGE_META[session.landing_page]
        ? session.landing_page
        : "overview";
    showView(landing);
    if (openId) openDrawer(openId);
  }

  boot().catch((err) => {
    const gate = $("#gate");
    if (gate) gate.innerHTML = `<p>${escapeHtml(err.message)}</p>`;
  });
})();
