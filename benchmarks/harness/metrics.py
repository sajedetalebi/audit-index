import json
import statistics

from collections import Counter
from pathlib import Path

from audit_trace.transcript import USAGE_FIELDS, load_session
from benchmarks.harness.runner import RunOutcome

UNAVAILABLE = "unavailable"


def benchmark_metrics(
    outcome: RunOutcome,
    adjudication,
    *,
    run_id: str,
    variant: str,
    indexing_time_sec: float | None = None,
) -> dict:
    """One run's metrics per the design's accounting protocol.

    Failed runs mark every token/metric field "unavailable" — never zero.
    billed_cost is "unavailable" whenever provider rates cannot be computed
    locally; indexing_time_sec is "unavailable" for variants without an
    index build.
    """
    m = {
        "run_id": run_id,
        "variant": variant,
        "failed": outcome.failed,
        "wall_clock_sec": round(outcome.duration_sec, 1),
        "exit_code": outcome.exit_code,
        "sessions": 0,
        "input_tokens": UNAVAILABLE,
        "cache_read_input_tokens": UNAVAILABLE,
        "cache_creation_input_tokens": UNAVAILABLE,
        "output_tokens": UNAVAILABLE,
        "thinking_tokens": UNAVAILABLE,
        "total_tokens": UNAVAILABLE,
        "billed_cost": UNAVAILABLE,
        "indexing_time_sec": UNAVAILABLE,
        "agent_count": 0,
        "tool_calls": 0,
        "unique_files_read": 0,
        "repeated_read_events": 0,
        "index_query_count": 0,
        "budget_stops": UNAVAILABLE,
        "tp": None,
        "fp": None,
        "fn": None,
        "disputed": None,
        "severity_tp": None,
        "coverage_gaps": UNAVAILABLE,
    }
    if outcome.failed:
        return m

    sessions = [load_session(p) for p in outcome.transcript_paths if p.is_file()]
    totals = {k: 0 for k in USAGE_FIELDS}
    thinking = 0
    tool_calls = 0
    index_queries = 0
    read_files: Counter[str] = Counter()
    agents = 0
    for s in sessions:
        if s.is_sidechain:
            agents += 1
        for msg in s.messages:
            if msg.usage:
                for k in USAGE_FIELDS:
                    totals[k] += msg.usage.get(k, 0)
                thinking += msg.usage.get("thinking_tokens", 0)
            tool_calls += len(msg.tool_uses)
            for tu in msg.tool_uses:
                if tu.name == "Bash":
                    cmd = str(tu.input.get("command", ""))
                    if cmd.startswith("audit-index"):
                        index_queries += 1
                if tu.name == "Read" and "file_path" in tu.input:
                    read_files[tu.input["file_path"]] += 1

    total = sum(totals.values())
    minutes = outcome.duration_sec / 60 if outcome.duration_sec else None
    m.update(
        {
            "sessions": len(sessions),
            "input_tokens": totals["input_tokens"],
            "cache_read_input_tokens": totals["cache_read_input_tokens"],
            "cache_creation_input_tokens": totals["cache_creation_input_tokens"],
            "output_tokens": totals["output_tokens"],
            "thinking_tokens": thinking,
            "total_tokens": total,
            "cache_read_per_minute": (
                round(totals["cache_read_input_tokens"] / minutes, 1)
                if minutes
                else UNAVAILABLE
            ),
            "indexing_time_sec": (
                round(indexing_time_sec, 1)
                if indexing_time_sec is not None
                else UNAVAILABLE
            ),
            "agent_count": agents,
            "tool_calls": tool_calls,
            "unique_files_read": len(read_files),
            "repeated_read_events": sum(read_files.values()) - len(read_files),
            "index_query_count": index_queries,
            "budget_stops": _budget_stops(outcome),
            "coverage_gaps": _coverage_gaps(outcome),
        }
    )
    if adjudication is not None:
        m.update(
            {
                "tp": adjudication.tp,
                "fp": adjudication.fp,
                "fn": adjudication.fn,
                "disputed": adjudication.disputed,
                "severity_tp": adjudication.severity_tp,
            }
        )
    return m


def _budget_stops(outcome: RunOutcome):
    meta = outcome.output_dir / "run-metadata.json"
    if not meta.is_file():
        return UNAVAILABLE
    try:
        data = json.loads(meta.read_text())
    except json.JSONDecodeError:
        return UNAVAILABLE
    return 1 if data.get("run_status") == "incomplete" else 0


def _coverage_gaps(outcome: RunOutcome):
    ledger = outcome.output_dir / "coverage-ledger.json"
    if not ledger.is_file():
        return UNAVAILABLE
    try:
        data = json.loads(ledger.read_text())
    except json.JSONDecodeError:
        return UNAVAILABLE
    if isinstance(data, list):
        units = data
    elif isinstance(data, dict):
        units = data.get("units", [])
    else:
        units = []
    return sum(
        1
        for u in units
        if isinstance(u, dict) and u.get("status") in ("deferred", "uncovered")
    )


def compare_runs(metrics: list[dict]) -> dict:
    """Per-variant aggregation vs baseline A, with honest caveats."""
    by_variant: dict[str, list[dict]] = {}
    for m in metrics:
        by_variant.setdefault(m["variant"], []).append(m)

    def mean(values):
        return sum(values) / len(values) if values else None

    def sd(values):
        return statistics.pstdev(values) if len(values) > 1 else None

    variants: dict[str, dict] = {}
    a_totals = [m["total_tokens"] for m in by_variant.get("A", []) if m["total_tokens"] != UNAVAILABLE]
    a_inputs = [m["input_tokens"] for m in by_variant.get("A", []) if m["input_tokens"] != UNAVAILABLE]
    for variant, runs in sorted(by_variant.items()):
        totals = [m["total_tokens"] for m in runs if m["total_tokens"] != UNAVAILABLE]
        inputs = [m["input_tokens"] for m in runs if m["input_tokens"] != UNAVAILABLE]
        tp = sum(len(m["tp"]) for m in runs if m["tp"])
        fp = sum(len(m["fp"]) for m in runs if m["fp"])
        fn = sum(len(m["fn"]) for m in runs if m["fn"])
        severity_tp: Counter[str] = Counter()
        for m in runs:
            if m["severity_tp"]:
                severity_tp.update(m["severity_tp"])
        entry = {
            "n": len(runs),
            "total_tokens_mean": mean(totals),
            "total_tokens_sd": sd(totals),
            "input_tokens_mean": mean(inputs),
            "input_tokens_sd": sd(inputs),
            "recall": tp / (tp + fn) if (tp + fn) else None,
            "precision": tp / (tp + fp) if (tp + fp) else None,
            "severity_tp": dict(severity_tp),
        }
        if variant != "A" and mean(totals) and mean(a_totals):
            entry["total_reduction_vs_A"] = round(1 - mean(totals) / mean(a_totals), 4)
        if variant != "A" and mean(inputs) and mean(a_inputs):
            entry["input_reduction_vs_A"] = round(1 - mean(inputs) / mean(a_inputs), 4)
        variants[variant] = entry

    notes = []
    if any(v["n"] < 3 for v in variants.values()):
        notes.append(
            "Sample-size caveat: fewer than 3 repeats for at least one "
            "variant — small samples cannot prove equivalence or safety; "
            "treat reduction and recall numbers as indicative."
        )
    return {"variants": variants, "notes": notes}


def write_report(comparison: dict, path: Path) -> None:
    lines = ["# Benchmark comparison", ""]
    for variant, v in comparison["variants"].items():
        lines.append(f"## Variant {variant}")
        lines.append(f"- n: {v['n']}")
        lines.append(f"- total tokens mean: {v['total_tokens_mean']}")
        lines.append(f"- input tokens mean: {v['input_tokens_mean']}")
        if "total_reduction_vs_A" in v:
            lines.append(f"- total reduction vs A: {v['total_reduction_vs_A']}")
        if "input_reduction_vs_A" in v:
            lines.append(f"- input reduction vs A: {v['input_reduction_vs_A']}")
        lines.append(f"- recall: {v['recall']}")
        lines.append(f"- precision: {v['precision']}")
        lines.append(f"- severity tp: {v['severity_tp']}")
        lines.append("")
    for note in comparison["notes"]:
        lines.append(f"- {note}")
    path.write_text("\n".join(lines) + "\n")
