# Prior art: Aider RepoMap

Reviewed 2026-12-12 from https://aider.chat/docs/repomap.html (milestone-1 inspection requirement). No code adopted.

## What it does

- Aider builds a concise map of the whole git repository: files, plus the most important classes/functions with their types and call signatures (critical definition lines, not bodies).
- The map is sent to the LLM with each change request. The LLM uses it to find which files to open for detail.
- For large repos the map is pruned: files are nodes, dependency edges connect them, and a graph ranking algorithm (PageRank-style, per Aider's blog) selects the most-referenced symbols that fit the active token budget (`--map-tokens`, default 1k).
- Generation uses universal-ctags (tree-sitter is used elsewhere in Aider for editing).

## What audit-index will do differently

- **Persistence and determinism** — Aider recomputes per chat turn; audit-index builds one content-hashed snapshot in SQLite and reuses it across agents and runs.
- **Typed, confidence-labeled edges** — Aider's edges are undirected dependency links; audit-index records edge kinds (contains, imports, declares, calls, ...) with extraction method and confidence (resolved/inferred/unresolved), and never presents syntactic references as resolved call targets.
- **Bounded query retrieval** — instead of one ranked map, audit-index serves query-specific views (overview, tree, search, source, neighbors, affected) each with `--max-tokens`, truncation markers, and continuation cursors.
- **Security orientation** — entry points, authorization annotations, dangerous sinks, and config keys are first-class index indicators; ranking is by security relevance + seed relationship, not centrality alone.
- **Audit discipline** — coverage states, uncertainty, parse failures, and a shared run ledger; indexing is never treated as security clearance.
