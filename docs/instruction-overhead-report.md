# Instruction-overhead measurement — Dec 1 run (session 7c50a066)

Measured 2026-12-12 with `benchmarks/measure_instructions.py` against the
pinned `~/.claude/skills/security-audit/*.md` files (16 markdown files,
~180KB total). Method: 64-line verbatim chunk matching of skill content
inside each session's user-message text; cache-read attribution = share ×
`cache_read_input_tokens`.

## Numbers

- Sessions measured: 116 (parent + 115 agents)
- Matched skill bytes: 16,707 of 1,663,673 total user bytes
- Aggregate share: **1.0%** — parent 3.5%, agents ~0% (p50 share = 0.000)
- Aggregate cache-read instruction estimate: ~12.1M of 669.8M cache-read
  tokens (1.8%)

## Verdict — the slimming candidate as framed does not apply to this run

The Dec 1 parent did **not** paste the skill's stage files into agent
prompts. Real agent prompts are short role briefs (~2KB, e.g. the
pinned-ref validator prompt) composed by the parent; the skill markdown
lived in the parent's context only. Therefore:

1. **"Stage-instruction slimming" for agents is not the lever** on
   Dec-1-style runs — there is nothing to slim in agent prompts.
2. The dominant cache-read cost (669.8M tokens, 95% of the raw total) is
   **per-session context replay**: each session re-sends its own growing
   conversation on every turn. Parent alone: 345M cache-read over ~8h.
3. The controlled benchmark still controls the parent prompt, so the
   ablation is reframed: **parent-prompt slimming** (a minimal CF_BASE vs
   the full skill load) becomes the optional Task-10 arm, and context
   growth becomes a measured metric per run (cache-read per wall-clock
   minute, reported in RESULTS.md) rather than a slimming target.

## Implication for the harness

- `benchmark_metrics` already reports the four token fields per run;
  RESULTS.md will add cache-read-per-minute per variant so context
  replay is visible as a first-class cost driver.
- The BugHunter arm is unaffected (its skills are per-class and were
  never the subject of this measurement).
