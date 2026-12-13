# Benchmark results — 2-run matrix + spike arms (2026-12-12)

Fixture: vuln-spring-kotlin (12 Kotlin sources, 5 planted vulns, labels
hidden from agents). n=1 per arm — **indicative only**, not proof.

| Variant | Skill / profile | Status | Wall | Raw total | Input | Confirmed recall | Notes |
|---|---|---|---|---|---|---|---|
| A | Cloudflare / standard, budget 10 | **incomplete** (run_status incomplete, exit 1) | 34.7 min | unavailable | unavailable | 0/5 confirmed; 1 `needs_validation` (SSRF → VULN-4 in substance) | run failed to finish: token metrics were never recorded; findings.json had the SSRF candidate but the run could not validate it |
| B | Cloudflare / quick, budget 8 (spike) | complete | 28.8 min | 23.8M | 1.12M | 1/5 (VULN-1 IDOR) | budget_stops: 1 |
| D | Cloudflare / standard, budget 10 + index-first adapter | complete | 55.8 min | 34.9M | 1.79M | 3/5 (VULN-1, VULN-2, VULN-4) | index built in 0.2s; **0 audit-index queries recorded in any agent transcript** |
| BH | Claude-BugHunter / cap 20 agents (spike) | complete | 15.0 min | 19.6M | 3.16M | 5/5 (+2 derived findings) | no index, by design |

Token definitions: `docs/token-accounting.md`. A's token cells are
`unavailable` in the stored metrics JSON (`A-1797075554.json`) because
the run failed — per the accounting protocol, failed runs never report
estimates. The stored per-run JSON is the primary source; this table is
a projection of it.

## Verdicts

1. **The D arm did not actually use the index.** The adapter block was
   injected as part 0, yet no agent ran a single `audit-index` query
   (measured: `index_query_count = 0` across all D transcripts). D's
   higher recall (3/5 vs A's 0 confirmed / B's 1) therefore cannot be
   attributed to index retrieval — it may come from the adapter's
   discipline text or run variance. **The adapter needs enforcement**:
   either the parent runs the queries itself and seeds each agent with
   bounded results, or the agent prompt must make index-first a
   mandatory first step. This is Plan 2's key finding.
2. **The A run did not finish cleanly** (run_status `incomplete`, exit 1)
   despite producing full artifacts and one needs_validation candidate.
   A clean A baseline requires a re-run or a larger budget.
3. **E go/no-go: NOT SUPPORTED YET.** Token reduction vs A is
   unmeasurable (A incomplete) and the index was never exercised by D,
   so the ≥40% gate is unmeasured. Per the spec, no recall or
   equivalence claim is made on these samples.
4. Cost picture (raw): D 34.9M ≈ B 23.8M + ~11M; cache-read is 89–95%
   of every arm — context replay, not retrieval, dominates cost, as
   measured in `docs/instruction-overhead-report.md`.

## Next steps (Plan 3 decisions, after adapter enforcement)

- Enforce index-first: parent-side query + seed injection (or a
  mandatory step-0 in agent prompts), then re-run D.
- Re-run A (or accept B as the working Cloudflare baseline).
- Skeleton views (HCP-validated) and role-tiering (DREA-validated) as
  ablation arms — see `docs/prior-art-graph-and-context.md`.
