# Headless dispatch spike — 2026-12-12

Two live headless audits on the planted-vulnerability fixture
(12 Kotlin sources, 5 planted vulns). User-approved with
`--permission-mode bypassPermissions`. Model: deepseek-v4-pro.

## Verdict: WORKS

Headless `claude -p` runs the full-audit workflow of both skills with
background subagent dispatch. Both runs produced measurable sessions and
complete artifacts. Two harness implications were found and are fixed.

## Run 1 — Cloudflare security-audit (quick, budget 8)

- Wall time: 1727s (~29 min)
- Sessions: 11 (parent + 10 agent transcripts, all dispatched headless)
- Tokens: input 1.12M / cache-read 21.8M / output 0.88M / thinking 0.43M
  → raw total 23.8M (cache reads 92% — context replay dominates even on
  a tiny fixture)
- Reads: 113 events, 24 unique files (89 repeats)
- Artifacts: run-metadata.json (profile `quick`, budget 8, scope_paths,
  source_ref pinned, worktree clean), coverage-ledger.json,
  findings.json, REPORT.md, FINDINGS-DETAIL.md, NEEDS-VALIDATION.md,
  architecture.md — all present
- Findings: 1 confirmed (IDOR in `OrderController.getOrder` — planted
  VULN-1); the other four planted vulns were not reported at this
  profile/budget
- Observation: 10 agent sessions against a budget of 8 — the matrix
  records actual agent counts per run and flags budget deviations

## Run 2 — Claude-BugHunter (static-repo pass, cap 20 agents)

- Wall time: 903s (~15 min)
- Sessions: 20 (parent + 19 agents)
- Tokens: input 3.16M / cache-read 14.9M / output 1.59M / thinking 0.70M
  → raw total 19.6M (cache reads 76%)
- Reads: 308 events, 16 unique files (292 repeats — heavy re-reading)
- Artifacts: REPORT.md in the plugin's impact-first format: 7 findings
  with CVSS, 7-Question Gate outcomes, coverage matrix, retractions.
  All five planted vulns found (IDOR, mass assignment, hardcoded secret,
  SSRF, SQL injection — the last two flagged latent) plus 2 derived
  findings (missing auth enforcement, user-record disclosure).
- Report claims the ground-truth file was never read by any agent —
  consistent with the staged copy excluding LABELS.md.

## Harness implications (both fixed, committed)

1. **Session discovery attribution** — the spike's global scan picked up
   concurrent sessions from other projects (this session included).
   `run_one` now scopes discovery to the run's project dir by path
   prefix (`session_prefix`, defaulting to the staged fixture's project
   slug); `test_run_one_ignores_foreign_sessions` pins it.
2. **BugHunter finding grammar** — the provisional `- A1 —` line grammar
   was wrong; the real report uses `### N. Title` sections with file
   refs in the body. The extractor now parses that format
   (`BH-<N>` fingerprints); the fake claude mirrors it.

## Untested / deferred

- Per-agent model overrides headless: not exercised — the role-tiering
  ablation remains conditional on a later check.
- `quick`-profile budget vs actual agent count needs a ruling before
  the matrix (record actuals, flag deviations).

## Cost baseline for pilot sizing

One run ≈ 20–24M raw tokens (input ~1–3M) and 15–30 minutes wall on
this fixture. A 10-run matrix (A×3, C×3, D×3, B×1) is roughly
200–240M raw tokens — dominated by cache reads.
