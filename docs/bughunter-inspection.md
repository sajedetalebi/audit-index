# Claude-BugHunter arm — inspection (BH variant)

Plugin: Claude-BugHunter v2.1.0 (elementalsouls, MIT), installed 2026-11-30
via `scripts/install.sh --no-shell` → 85 skills in `~/.claude/skills/`
(the `hunt-*` family, `bb-methodology`, `triage-validation`, `report-writing`,
`bugcrowd-reporting`, …) and 16 slash commands. Prior reference run:
the 2026-11-30 BugHunter report against an internal production service
(report kept in that repo's `security-reports/`, not published here).

## Static-repo invocation model (what the BH prompt must describe)

1. **PART 0 engagement type** (`bb-methodology`): "Internal audit — static
   greybox, own code, read-only. No live requests; the plugin's live-target
   payload phases are skipped by policy." The prompt must carry this line.
2. Per-class passes: agents load each relevant `hunt-*` skill and apply its
   source-sink patterns to the code; every candidate is verified by direct
   code reads at file:line.
3. `triage-validation` 7-Question Gate applied to each finding before it
   enters the report; one wrong answer kills the finding.
4. Report in the plugin's impact-first format (sections by severity class).

## Finding ID format (what the extractor parses)

The prior report uses letter-class IDs with numeric suffixes:
`A` auth (A1–A9), `B` exposure (B1–B15), `C` CI/CD (C1–C5), `H` request-side
hunts (H1–H6), `P` persistence (P1–P3), `R` misc classes (R1–R13).
The extractor keys on lines matching `^[A-Z][0-9]+[.:)]` plus their title
and file references. Exact block grammar is pinned from the spike run's
report before the matrix (recorded in `docs/bughunter-inspection.md` at
that time).

## Constraints for the BH arm

- Runs unmodified — **no audit-index, no index, no tree** (user decision).
- Never part of the matched A/C/D comparison; reported separately beside B.
- Same fixture copy, same hidden labels, same adjudication code path.
