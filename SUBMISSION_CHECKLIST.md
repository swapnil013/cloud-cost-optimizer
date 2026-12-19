# Final submission checklist

Send everything to: **florencia.vattino@andela.com** (before Monday)

## Required artifacts

- [x] **Tagle.ai Tag summary** — `TAGLE_SUMMARY.md` (from Dec 18, 2026 assessment: AI Operator / Pioneer)
- [x] **Public GitHub repository link** — https://github.com/swapnil013/cloud-cost-optimizer (owner **`swapnil013`**, public)
- [x] **`prompts.md`** — full AI prompt audit log (Cursor end-to-end)
- [x] **AI-generated presentation** — `PRESENTATION.md` (export to PPT optional)
- [x] **Cloud teardown confirmation** — `CLOUD_TEARDOWN.md` (no paid cloud used)

## Phase 2 — Project 1 coverage

- [x] Python-based, API-first FinOps app  
- [x] Free-tier DB: SQLite (`CCO_DATABASE_URL` for Postgres)  
- [x] Ingest AWS/Azure billing exports JSON/CSV  
- [x] Identify orphaned resources (disks, idle VMs, …)  
- [x] Generate CLI / API decommission packs (human-gated)

## Phase 3 — Vibe coding

- [x] Same AI tool end-to-end (Cursor)  
- [x] No manual candidate code edits  
- [x] Timer + Elapsed Time each response  
- [x] Required kickoff prompt logged as Prompt 1 in `prompts.md`

## Suggested git remote

```bash
cd cloud-cost-optimizer
git init
git add .
git commit -m "feat: Aether FinOps Cloud Cost Optimizer (Andela vibe-coding)"
# Login to personal GitHub (swapnilpandey200295@gmail.com), then:
gh repo create cloud-cost-optimizer --public --source=. --remote=origin --push
```

## Email body sketch

Subject: Andela Vibe Coding — Cloud Cost Optimizer (Swapnil Pandey)

- GitHub: https://github.com/swapnil013/cloud-cost-optimizer  
- Tagle: AI Operator / Pioneer — see TAGLE_SUMMARY.md  
- Demo: `/login` → alex@northwind.io / aether2024  
