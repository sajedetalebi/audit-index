# audit-index

A local, deterministic repository index for token-efficient agentic
security audits. Builds a content-hashed SQLite snapshot of a repository
(file inventory, Tree-sitter symbols, indicators, edges) and serves
bounded, JSON-first queries so audit agents explore the index instead of
re-reading source. Ships with `audit-trace`, a Claude Code transcript
analyzer that measures token spend and repeated file delivery.

Design and rationale: see the companion spec
(`docs/security-audit-index-spec.md` in the gateway repo) and
`docs/upstream-security-audit-pin.md` for the pinned Cloudflare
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
audit-index search --kind {entrypoint,symbol,indicator} [--query Q] [--db PATH] [--max-tokens N]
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
  (parent transcript + its `subagents/` directory) and reconciles the
  total against the motivating 1.5M-token figure.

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

- `meta.est_tokens` is a conservative `ceil(chars/4)` estimate.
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

- Extraction is syntactic (Tree-sitter): no resolved call graph, no
  taint analysis. Edges are `contains`/`declares` only in this release,
  marked `method: syntax`.
- The token estimator is a conservative heuristic, not the provider
  tokenizer.
- Kotlin/Java are parsed; other languages are inventoried only.

## Measured

Real smoke run, 2026-12-12, gateway repo at commit `8f570102`:

- `audit-index build --root <gateway>`: 2814 files (kotlin 298, java 106,
  yaml 10, xml 25, json 2, dockerfile 1, markdown 20), ~1.2s wall
  including uv startup, db 3.2MB.
- `overview` (default 2000-token budget): 183 entrypoints (36 shown,
  flagged truncated), 28 controller annotations, 10 dangerous sinks,
  1 parse error.
- `audit-trace report --session-id 7c50a066-...` on the Dec 1 Cloudflare
  audit: 116 sessions, 1208 file reads of 310 unique files (74% repeats),
  input 20.0M / cache-read 669.8M / output 13.3M tokens.
- Web repo (`~/Developer/tapsell/web`), 2026-12-12: 1714 files
  (kotlin 1595, note: sources live under `src/main/java/`), ~1.4s
  including uv startup, db 4.0MB. `overview`: 956 entrypoints (33 shown,
  flagged truncated), 70 controller + 55 auth annotations, 1 dangerous
  sink, 11 parse errors. `tree`, `search`, `source`, and `neighbors`
  exercised end-to-end.

## Fixtures

`fixtures/vuln-spring-kotlin` is the controlled benchmark target with
five planted vulnerabilities. `LABELS.md` is the ground truth and must
be kept out of agent view during benchmark runs.
