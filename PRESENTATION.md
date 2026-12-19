# Aether FinOps — Cloud Cost Optimizer & Remediation Engine

**Andela Graduate Vibe Coding Challenge · Phase 2 Project 1**  
Python · API-first · SQLite · Cursor-only (“vibe coding”)  
**Developed by Swapnil Pandey** · Tagle stage: AI Operator / Pioneer

---

## 1. Problem (FinOps)

Cloud estates accumulate silent waste:

- Unattached disks, idle/stopped VMs, unused IPs  
- Oversized compute, aged snapshots, low-use NAT  
- Missing tags that block showback  
- MoM spend spikes without owners or runbooks  

Finance and engineering need a **shared console**: see waste → prioritize → **human-gated** decommission commands.

---

## 2. Solution

**Aether** is a Python **API-first** FinOps console that:

1. Ingests AWS/Azure billing + inventory (**CSV/JSON**)  
2. Detects **orphaned / idle** waste (9 categories)  
3. Generates **provider CLI + SDK** remediation (never auto-executes)  
4. Scores FinOps health, budgets, anomalies, savings simulation  
5. Ships a mature UI: login · sidebar · Optimize · Monitors · Settings (password)

**Database:** SQLite free-tier (Postgres-ready via `CCO_DATABASE_URL`).

---

## 3. Architecture

```
Billing/inventory CSV|JSON
        │
        ▼
 FastAPI ingest ──► SQLite (resources, findings, users, budgets, audit)
        │
        ├── Detection engines (orphan / idle / rightsizing / tags)
        ├── Opportunity portfolio (effort · risk · annualized $)
        ├── Anomaly + alert sweep
        ├── Remediation CLI/API + runbook ZIP
        └── Auth (demo org users, hashed passwords)
                │
                └── Dashboard (CloudZero-style sidebar)
```

**Stack:** FastAPI · SQLAlchemy 2 · Pydantic v2 · Jinja2 · pytest · Docker · GitHub Actions

---

## 4. Phase 2 requirement coverage

| Requirement | Evidence |
|-------------|----------|
| Python-based | `app/`, `scripts/`, pytest |
| API-first | `/api/*` OpenAPI at `/docs` |
| Free-tier DB | SQLite under `data/` |
| Ingest AWS/Azure JSON/CSV | `/api/ingest` + `sample_data/` |
| Orphan detection | Unattached disks, idle VMs, +7 more |
| CLI/API to decommission | Finding remediation fields + Export CLI pack |

---

## 5. Demo flow (~6 minutes)

1. Open http://127.0.0.1:8000/login → `alex@northwind.io` / `aether2024`  
2. Overview — FinOps grade, waste KPIs, simulator  
3. Optimize — filter recommendations → Remediate drawer → Copy CLI  
4. Settings — change display name / password / notification prefs  
5. Monitors — anomalies & audit; Export CLI pack ZIP  

---

## 6. Vibe coding (Phase 3)

- **Single AI tool:** Cursor end-to-end  
- **No manual code edits** by the candidate  
- **Audit log:** `prompts.md`  
- **Timer:** started at kickoff; Elapsed Time reported each turn  

---

## 7. Tagle alignment (submission)

- Stage **AI Operator** · pattern **Pioneer** (Architect edge)  
- Dimensions: Innovation 95 · Growth/Competence 92 · Autonomy 89 · Relatedness 85  
- Applied Tagle advice: human-gated high-stakes remediation; fail-fast MVP UI; pytest as automated eval  

Full write-up: `TAGLE_SUMMARY.md`

---

## 8. Cloud cost confirmation

No paid cloud was required for this build. Sample CUR-like files only.  
See `CLOUD_TEARDOWN.md`.

