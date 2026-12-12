---
name: audit-index
description: Token-bounded repository index queries for source exploration. Loaded explicitly by a coordinating parent only — never automatically; the parent injects the adapter block into every participating agent's prompt as part 0.
---

# audit-index adapter

This skill is **never loaded automatically** and never triggers on task
content. A coordinating parent uses it explicitly:

1. Build the index once: `audit-index build --root <target> --db <db>`.
2. Copy `adapter-block.md` verbatim into every participating agent's
   prompt as **part 0** (before the agent's role preamble), substituting
   `{DB_PATH}` with the actual database path.
3. Keep hunter conclusions separate from verifier inputs; independent
   verifiers read primary evidence, never cached index output alone.

The adapter block is the source of truth in the audit-index repository
(`adapter/adapter-block.md`); re-run `adapter/install.sh` after edits.
