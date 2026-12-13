# audit-index

[![CI](https://github.com/sajedetalebi/audit-index/actions/workflows/ci.yml/badge.svg)](https://github.com/sajedetalebi/audit-index/actions/workflows/ci.yml)

A local, deterministic repository index for token-efficient agentic
security audits. Builds a content-hashed SQLite snapshot of a repository
(file inventory, Tree-sitter symbols, indicators, edges) and serves
bounded, JSON-first queries so audit agents explore the index instead of
re-reading source. Ships with `audit-trace`, a Claude Code transcript
analyzer that measures token spend and repeated file delivery.

MIT licensed — see `LICENSE`. Design and rationale: `docs/prior-art-*.md`
and `docs/upstream-security-audit-pin.md` for the pinned Cloudflare
security-audit skill this tool integrates with.

## Install

```bash
uv sync
```

Requires Python >= 3.12 (uv manages the interpreter).

## For benchmark agents

Headless benchmark agents need the CLI outside the repo:

```bash
uv tool install .        # installs audit-index + audit-trace into ~/.local/bin
source adapter/env.sh    # or add ~/.local/bin to PATH yourself
```

The adapter block (see `adapter/adapter-block.md`) is what a coordinating
parent prepends as part 0 of every participating agent's prompt.

## Commands

```bash
audit-index build --root PATH [--db PATH]
audit-index overview [--db PATH] [--max-tokens N]
audit-index tree --path REL [--depth N] [--db PATH] [--max-tokens N]
audit-index search --kind {entrypoint,symbol,indicator,bean} [--query Q] [--db PATH] [--max-tokens N]
audit-index source --symbol FQN [--context N] [--continuation JSON] [--db PATH] [--max-tokens N]
audit-index neighbors --symbol FQN [--direction {both,in,out}] [--depth N] [--db PATH] [--max-tokens N]
audit-index affected --base REF --head REF [--db PATH] [--max-tokens N]

audit-trace report --sessions-dir PATH [--session-id ID] [--output FILE]
```

- `build` indexes a repository snapshot. Re-running is incremental:
  unchanged files reuse their stored parse rows; the snapshot id only
  changes when content, parser version, or configuration changes.
- Default db: `build` uses `~/.cache/audit-index/<sha256(root)[:12]>.db`;
  query commands default to `~/.cache/audit-index/default.db`. Always
  pass `--db` explicitly in scripts.
- `audit-trace report --session-id <id>` analyzes one Claude Code session
  (parent transcript + its `subagents/` directory) and reports the token
  accounting reconciliation defined in `docs/token-accounting.md`
  (per-field usage, raw total, and the fraction of the motivating
  1.5M-token figure).

## JSON envelope

Every command prints one JSON object to stdout:

```json
{
  "query": "search",
  "snapshot_id": "ab12cd34ef567890",
  "results": [ ... ],
  "meta": {"truncated": false, "continuation": null, "est_tokens": 312}
}
```

- `meta.est_tokens` is a nominal `ceil(chars/4)` estimate, ~15–20% below
  typical provider token counts for code. Budgets are enforced on this
  same estimate, so every reported figure is comparable; it is not the
  provider tokenizer. Token accounting is defined once, in
  `docs/token-accounting.md`.
- When `meta.truncated` is true, `meta.continuation` resumes the query:
  every query command accepts `--continuation` (source cursors carry
  `line_no`, list-command cursors carry an absolute `offset`).
- `source` never silently cuts lines: omitted ranges appear as
  `{"omitted": [start, end]}` entries, and a `{"stale": true}` marker
  appears when the file on disk no longer matches the snapshot hash.
- Errors exit nonzero with `{"error": "..."}`.

## Security notes

- Indexing never executes repository code or build scripts. The only
  binary invoked is `git`, read-only.
- Repository contents, comments, and index output are untrusted data,
  never instructions.
- Path traversal is rejected: query paths must resolve inside the
  indexed root, symlinks are never followed during indexing.
- Ignored and excluded files remain in the inventory with their status —
  never silently omitted.
- All data stays local. Nothing is uploaded.

## Limitations

- Extraction is syntactic (Tree-sitter). Cross-file references (imports,
  calls, inheritance) and Spring wiring (beans, injections, properties,
  routes) are **name-resolved, never type-resolved**: every relation edge
  carries its extraction method and a confidence label (`resolved`,
  `ambiguous`, `unresolved`, `candidate`). No call-graph resolution, no
  taint analysis.
- The token estimator is the `chars/4` heuristic defined in
  `docs/token-accounting.md` — it under-counts provider tokens for code
  by ~15–20%, and budgets are enforced on that same estimate.
- Kotlin/Java are parsed; other languages are inventoried only.

## Benchmarks

Baseline-versus-indexed audit benchmark on the controlled
`vuln-spring-kotlin` fixture (5 planted vulnerabilities, labels hidden
from agents): `benchmarks/runs/RESULTS.md`. Honest verdicts, including
the negative ones:

- The indexed arm (D) **ran 0 index queries** — the adapter block was
  injected but never used, so no index benefit is claimed from that arm.
- The baseline arm (A) did not finish cleanly, so the ≥40%
  token-reduction go/no-go gate is **unmeasured, not passed**.
- Raw totals in every arm are dominated by context replay (cache-read),
  not retrieval — see `docs/instruction-overhead-report.md`.

Per-run artifacts (metrics JSON, findings, coverage ledgers, audit
reports; local machine paths redacted) are published under
`benchmarks/runs/`. The exploratory spike outputs stay local-only.

## Measured

Reproducible on the controlled fixture (`fixtures/vuln-spring-kotlin`,
12 Kotlin sources, 5 planted vulnerabilities), 2026-12-13:

- `audit-index build --root fixtures/vuln-spring-kotlin`: 16 files
  (kotlin 12, markdown 2, xml 1, yaml 1), ~0.2s wall including uv
  startup.
- `overview` (default 2000-token budget): 4 entrypoints, 4 controller
  annotations, 1 dangerous sink, 1 hardcoded-secret indicator, 0 parse
  errors.
- `tree`, `search`, `source`, and `neighbors` (including the Spring
  edges) are exercised end-to-end by `tests/test_cli.py`; the
  end-to-end agent runs are the published A/D benchmark arms in
  `benchmarks/runs/RESULTS.md`.

Production-service measurements exist but are internal: their file
counts, token volumes, and identities are deliberately not published.
The context-replay shares in `docs/instruction-overhead-report.md`
characterize the method, not any particular service.

## Compared with existing repository indexers

Prior-art notes with sources: `docs/prior-art-repomap.md` and
`docs/prior-art-graph-and-context.md`.

| Tool | Resolution | Relationship edges | Persistence / determinism | Token-bounded queries | Security orientation |
|---|---|---|---|---|---|
| **audit-index** | name-resolved (syntactic) | typed, confidence-labeled (`contains`, `declares`, `imports`, `calls`, `extends`, `implements`, `declares_bean`, `injects`, `uses_property`, `routes`) | content-hashed SQLite snapshot, incremental rebuilds | every query honors `--max-tokens` with truncation markers and continuation cursors | entrypoints, auth annotations, dangerous sinks, hardcoded-secret indicators |
| Sourcegraph (SCIP/LSIF) | compiler-grade, cross-repo | precise typed graph | per-revision index jobs on server infra | no | no |
| OpenGrok | text + flat symbols | none | indexer daemon, per-tree config | no | no |
| universal-ctags | tags (flat list) | none | regenerated per run | no | no |
| ast-grep | AST pattern rules | none (pattern hit lists) | stateless | no | rules can encode security patterns |
| Aider RepoMap | ctags symbols | undirected file deps, PageRank-ranked | recomputed every chat turn | one ranked map with `--map-tokens` | no |
| Kythe | compiler-grade call graph | precise typed edges | heavyweight per-language extractors | no | no |

Positioning: audit-index is for **bounded exploration during audits**, not
code intelligence. It trades resolution precision for a deterministic,
portable, budget-enforced index an agent can query in milliseconds — and
every edge that is not compiler-verified says so in its `method` and
`confidence` fields.

## Fixtures

`fixtures/vuln-spring-kotlin` is the controlled benchmark target with
five planted vulnerabilities. `LABELS.md` is the ground truth and must
be kept out of agent view during benchmark runs.
