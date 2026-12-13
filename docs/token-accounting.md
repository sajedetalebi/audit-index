# Token accounting

One definition per number, used identically by the index CLI, the trace
analyzer, the benchmark harness, and every published result. This
document is the reference; anything that disagrees with it is a bug.

## 1. Index query budgets (`--max-tokens`)

- Unit: `est_tokens(text) = max(1, ceil(len(text) / 4))` — character
  count divided by four, rounded up, minimum one.
- Applies to: every `audit-index` query, its truncation decisions, and
  the `meta.est_tokens` field of the JSON envelope.
- Honest characterization: a **nominal, deterministic estimate**. For
  Kotlin/Java source it under-counts provider tokens by roughly 15–20%
  (provider tokenizers run about 3.3–3.5 characters per token on code);
  for plain prose it can slightly over-count. It is **not** the provider
  tokenizer, and is never presented as one. Its job is comparability:
  budget, truncation, and reporting all use the same unit, so a reported
  `est_tokens` and the budget that produced it are directly comparable.

## 2. Provider-reported usage (audit-trace, benchmark harness)

Read from Claude Code transcripts and summed per session and per run,
exactly as the provider reports them:

- `input_tokens`
- `cache_creation_input_tokens`
- `cache_read_input_tokens`
- `output_tokens`
- `thinking_tokens` (from `output_tokens_details`; reported separately,
  **not** added into `output_tokens` or any total)

Derived:

- `raw_total = input + cache_creation + cache_read + output`. This counts
  every token processed, including cache reads. It is a volume measure,
  **not a bill** and not "spend".
- `non_cache_tokens = input + cache_creation + output` — the volume that
  would be billed at full input/output rates.
- `billed_cost` is always `unavailable` unless provider rates are
  supplied; no code path estimates a bill without rates.

Failed runs report every token field as `"unavailable"`, never as zero
and never as an estimate.

## 3. Reconciliation with the motivating 1.5M-token figure

The ~1.5M-token figure originally reported for one production audit is
the project's motivating number. `audit-trace report` reconciles it
instead of assuming it, and reports:

- `raw_total` (definition above),
- `non_cache_tokens`,
- `cache_read_tokens`,
- each as a fraction of the motivating figure.

On the measured production session the raw total was two orders of
magnitude above the motivating figure, ~95% of it cache-read (absolute
volumes are internal and withheld; shares are published in
`docs/instruction-overhead-report.md`). The reported figure was the
trigger for this project, not a ceiling.

## 4. Published benchmark tables

`benchmarks/runs/RESULTS.md` uses the same definitions: "Raw total" is
§2 `raw_total`; "Input" is §2 `input_tokens`. Fields a run did not
record are shown as `unavailable` — never zero, never an estimate. The
stored per-run metrics JSON (`benchmarks/runs/*.json`) is the primary
source; the table is a projection of it.
