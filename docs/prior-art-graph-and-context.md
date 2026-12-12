# Prior art — graph navigation, context pruning, and decoupled agents

Reviewed 2026-12-12 from the user's reference list. Each entry mapped to
audit-index's design: what it validates, what we adopt, where we already
cover it.

| Reference | Core idea | Verdict for audit-index |
|---|---|---|
| **Aider RepoMap** (aider.chat) | Tree-sitter tags + PageRank over file deps, fixed token budget | Already reviewed in Plan 1 (`docs/prior-art-repomap.md`); the budget idea is in every query. Ranking by centrality alone is rejected by the spec — our score adds risk/seed/novelty. |
| **Hierarchical Context Pruning** (arXiv 2406.18294) | Function-level repo model; keep topological file deps, prune function implementations in dependent files — completion accuracy does not drop | **Directly validates the skeleton-views candidate**: signature-level content on dependency paths preserves accuracy while cutting tokens. Adopt: Plan 3's `source --mode skeleton` should elide bodies on *dependent* files but keep full bodies for the file under investigation. |
| **FV-RAG Code Audit** (DOI 10.1145/3810280.3810329) | LLM code-audit agent combining RAG with program analysis (CPG-style) for vuln detection | Confirms the spec's "prefer existing compiler/static-analysis tooling over inventing a language analyzer". Adopt: Plan 3 evaluates Joern (already spec'd) rather than hand-rolled data-flow. |
| **codebadger** (arXiv 2603.24837) | MCP server exposing Joern's CPG as high-level tools: program slicing, taint tracking, data-flow, semantic navigation — no LLM-written CPG queries | The strongest template for Plan 3's compiler-aware phase: expose *predefined* high-level queries, never make agents write graph queries. Our `neighbors`/`source` commands are the syntax-level analog; a Joern-backed variant is the follow-on. |
| **DREA** (arXiv 2607.13439) | Decouples reasoning from exploration: a strong planning agent forms hypotheses, a **lightweight explorer agent** retrieves repository context on demand; goal-directed context acquisition is the main accuracy driver and keeps cost down | **Directly validates the whole architecture** and two candidates: bounded index retrieval IS the cheap explorer, and the role-based model tiering candidate (cheap model for exploration, strong model for verification) has prior-art support. Adopt in the ablation. |
| **repo-map skill** (github.com/Tomatio13/repo-map-skill) | Agent skill: tree-sitter + PageRank → ranked read order for first-pass exploration, staleness checks | Confirms the skill-adapter packaging. Its staleness check maps to our snapshot-hash freshness. Ours differs: persistent graph + typed edges + confidence, and ranking is not PageRank-only. |

## What changes in Plan 3 because of this review

1. Skeleton views gain a specificity rule from HCP: bodies are elided on
   *dependency* files; the investigated file keeps full bodies.
2. Compiler-aware phase follows codebadger: predefined high-level Joern
   tools (slicing, taint), never agent-written queries.
3. Role-based model tiering gets a named prior: DREA's planner/explorer
   split (strong reasoner + cheap retriever) — benchmarked as an
   ablation arm before adoption.
