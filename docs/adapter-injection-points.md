# Upstream Cloudflare security-audit — injection points

Pinned revision: hashes in `docs/upstream-security-audit-pin.md` (Plan 1).
Inspected 2026-12-12. All agent prompts are parent-composed; the adapter
block is prepended as **part 0** of each. Nothing below is an upstream
patch — injection only.

## Agent roles and their prompt sites

| Agent role | Platform role | Prompt defined in | Existing ordered parts | Part 0 injection site |
|---|---|---|---|---|
| Reconnaissance | `research` (parallel, return facts, write no files) | RECONNAISSANCE.md | 4 baseline recon calls + optional focused agents | Before the recon fact-gathering instructions |
| Hunter | `general` (one structured JSON result through the Task tool) | HUNTING.md "Required hunter prompt" | 9 numbered parts (role preamble; architecture.md verbatim; coverage ids; selected attack-class blocks; excluded blocks; core method + promotion; validation rules; carried exclusions; scratch/allowlist/contract) | Before part 1 (the role preamble) |
| Candidate verifier | fresh agent per candidate | VALIDATION-AND-REPORTING.md "Candidate-verifier prompt" (Phase 3) | verifier prompt + promotion procedure copied verbatim | Before the verifier prompt |
| Final-record verifier | fresh agent | VALIDATION-AND-REPORTING.md Phase 5 | fresh-eyes record verification | Before the Phase 5 prompt |
| Coverage critic | `general` | HUNTING.md "Coverage-critic waves" | post-wave + final-clean critic prompts | Before the critic prompt |

## Run mechanics the harness pins

- **Profiles** (SKILL.md "Run profiles and scope"): `quick` (one hunter wave, one final critic, verifiers double as record verifiers), `standard` (default; separate candidate validation and final record verification), `deep` (split units, independent second pass). Profile is recorded in `run-metadata.json` and stated in the report. Profiles change breadth and redundancy, never the evidence bar.
- **Budget** (SKILL.md "Cost budget"): `budget` in `run-metadata.json` = maximum agent invocations across all phases. Strict gate before any recon agent; minimum for quick = 4 recon + 1 critic + 1 verifier. Budget exhaustion must surface as `run_status: "incomplete"` with a reason — never silent thinning.
- **Output directory** (SKILL.md "Full audit setup"): default `~/security-audit-skill/<repo-name>/run-<N>`; the parent selects it and verifies ignore rules when inside the target. The harness passes an explicit output dir per run.
- **Phases**: 1 recon → 2 hunting waves → 3 candidate validation → 4 findings.json → 5 final verification → 6 reports (REPORT.md, FINDINGS-DETAIL.md, NEEDS-VALIDATION.md).
- **Source ref**: the parent pins the reviewed commit and records worktree dirtiness; verifiers read the pinned ref, not the worktree.

## License

Upstream: https://github.com/cloudflare/security-audit-skill — **MIT License,
Copyright (c) 2025-2026 Cloudflare, Inc.** (fetched 2026-12-12; closes
Plan 1's open license item). The local installation carries no LICENSE file;
the pin doc's hashes remain the revision reference.
