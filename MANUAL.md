# audit-index — Run Manual

How to index a repository and produce the prioritized markdown report.

## 1. Install (once per machine)

```bash
cd ~/Developer/tapsell/tapsell/audit-index
uv tool install .        # installs audit-index + audit-trace into ~/.local/bin
```

## 2. Index a project

```bash
audit-index build --root ~/Developer/tapsell/web --db /tmp/web-test.db
```

- First build: parses every Kotlin/Java file (~1.4s for 1715 files).
- Rebuilds are incremental: unchanged files reuse their stored symbols;
  the snapshot id only changes when content actually changed.
- `--db` may be omitted (then a per-project cache db is used under
  `~/.cache/audit-index/`), but explicit `--db` is recommended.

## 3. Generate the markdown report

```bash
audit-index report --db /tmp/web-test.db
```

- Without `--out`, the report is written to **`<target-project>/reports/REPORT.md`**
  (e.g. `~/Developer/tapsell/web/reports/REPORT.md`).
- With `--out DIR`, it is written to `DIR/REPORT.md`.

**Report contents** (in order):

1. `## Issues` — prioritized list, the headline:
   - `critical` — hardcoded secret matches in source
   - `high` — dangerous sinks (HTTP clients, URL fetches, SQL
     statements, process exec) and controllers without visible
     authorization annotations
   - `low` — files with parse errors (not fully indexed)
   - Every row says **Verify in source** — the index points, it never
     convicts. Authorization may live in filters/config, not annotations.
2. `## Analysis` — languages, indicator counts, entry-points table
   (bounded: "200 shown of 956"), top-level tree with collapsed counts.
3. `## Parse errors` — files the parser could not fully read.

## 4. Query commands (JSON to stdout)

```bash
audit-index overview --db /tmp/web-test.db
audit-index tree --path src --depth 2 --db /tmp/web-test.db --max-tokens 1000
audit-index search --kind entrypoint --db /tmp/web-test.db
audit-index search --kind indicator --db /tmp/web-test.db
audit-index source --symbol <fqn> --db /tmp/web-test.db
audit-index neighbors --symbol <fqn> --direction both --depth 2 --db /tmp/web-test.db
audit-index affected --base HEAD~1 --head HEAD --db /tmp/web-test.db
```

All queries honor `--max-tokens` (default 2000). When a result is cut,
`meta.truncated` is true and `meta.continuation` resumes it:
`--continuation '<cursor-json>'`. Source lines are never dropped
silently — omitted ranges are marked, and a `stale` marker appears when
the file changed since the snapshot.

## 5. Measure token usage of any Claude session

```bash
audit-trace report --sessions-dir ~/.claude/projects/<project-slug> --session-id <id>
```

Reports the four token fields (input / cache-read / cache-write /
output), thinking tokens, per-agent breakdown, and repeated file reads.

## 6. Limits (read before trusting output)

- Extraction is **syntactic** (Tree-sitter). No resolved call graph, no
  taint analysis in this release. Sinks and secrets are text-pattern
  matches — false positives are expected and flagged for verification.
- Indexing never executes repository code; it only reads files and runs
  the `git` binary.
- The index is a map, never security clearance.
