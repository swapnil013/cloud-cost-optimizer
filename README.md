# Aether FinOps — Cost Optimizer

Premium API-first **FinOps** console: ingest AWS/Azure billing exports (CSV/JSON), detect **orphaned / idle** resources, and generate **decommission CLI + API** packages — human-gated, never auto-executed.

Built for the Andela **Graduate Vibe Coding Challenge** with Cursor as the sole coding agent.

**Repo:** https://github.com/swapnil013/cloud-cost-optimizer · **Author:** Swapnil Pandey (`swapnilpandey200295@gmail.com`)

## Product flow (v3.2 — mature FinOps console)

Inspired by CloudZero (sidebar + Optimize + Monitors), Vantage savings widgets, and FinOps Foundation usage-optimization:

0. **Sign-in** — demo org login (enterprise gate; not full SSO)  
1. **Overview** — FinOps pulse grade, spend/waste charts, top recommendations, adoption simulator  
2. **Optimize** — portfolio strip, search/filters/sort, effort & risk, remediation drawer  
3. **Spend** — multi-month trend, budgets, capability mix  
4. **Monitors** — anomalies, alert sweep, audit trail  
5. **Inventory / Accounts / Settings** — resources, connected clouds, workspace posture  

Human-gated only — commands are generated, never auto-executed against cloud.

### Demo login

| Email | Password | Role |
|-------|----------|------|
| `alex@northwind.io` | `aether2024` | FinOps Analyst |
| `jordan@northwind.io` | `aether2024` | Platform Engineer |

Open http://127.0.0.1:8000/login — **Sign in** or **Create account**, then the console.

### After login (what each place does)

| Area | Purpose |
|------|---------|
| **Overview** | Workflow map + scorecard (spend, waste, quick wins) |
| **Import data** | Upload CSV/JSON or one-click **sample files** → auto-detect |
| **Recommendations** | Review findings → copy decommission CLI (never auto-run) |
| **Cost explorer** | Trends, budgets, services from billing imports |
| **Alerts** | MoM anomalies, budget alerts, audit trail |
| **Resources** | Inventory powering idle/orphan detection |
| **Settings** | Profile, password, landing page, notifications (top-right user menu) |

**Settings** (avatar menu → Settings): profile, password (PBKDF2 in SQLite), landing page, adoption %, notification prefs, read-only detection thresholds.

## Quick start

Requires **Python 3.11+** (3.13 recommended).

```bash
cd cloud-cost-optimizer
# Prefer: py -3.13 -m venv .venv
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
python scripts/seed.py
uvicorn app.main:app --reload --port 8000
```


Open:

- Dashboard: http://127.0.0.1:8000/
- OpenAPI: http://127.0.0.1:8000/docs

## API map

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Liveness |
| GET | `/api/summary` | Dashboard aggregates |
| POST | `/api/ingest` | Upload CSV/JSON (`provider` form field) |
| POST | `/api/scan` | Run orphan/waste detection |
| GET | `/api/findings` | List findings |
| PATCH | `/api/findings/{id}` | Update status |
| GET | `/api/recommendations` | Prioritized FinOps actions |
| GET/POST | `/api/budgets` | Budget burn tracking |
| GET/POST | `/api/accounts` | Cloud accounts |

## Sample data

`sample_data/` includes realistic AWS/Azure inventory + billing exports. `scripts/seed.py` loads them and runs an initial scan.

## Docker

```bash
docker compose up --build
```

## Tests

```bash
pytest -q
```

## Design notes

- **Human-in-the-loop**: remediation is generated, never auto-executed against live clouds
- Detection thresholds configurable via `CCO_*` env vars (see `app/config.py`)
- `prompts.md` is the full AI prompt audit log required by the challenge

## Cloud cost confirmation

This project uses **local SQLite** and sample files only. **No cloud accounts were created** and **no billable cloud resources were provisioned**. Nothing to decommission for this submission.

## License

MIT — assessment / portfolio use.
