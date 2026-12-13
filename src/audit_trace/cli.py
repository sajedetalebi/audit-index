import argparse
import json

from pathlib import Path

from audit_trace.metrics import aggregate_metrics
from audit_trace.transcript import load_run

MOTIVATING_TARGET = 1_500_000


def run_report(sessions_dir: Path, session_id: str | None) -> dict:
    if session_id is not None:
        run = load_run(sessions_dir, session_id)
        metrics = aggregate_metrics(run)
        payload = metrics.to_dict()
        payload["motivating_figure_reconciliation"] = {
            "target": MOTIVATING_TARGET,
            "raw_total": metrics.totals["total"],
            "non_cache_tokens": (
                metrics.totals["input_tokens"]
                + metrics.totals["cache_creation_input_tokens"]
                + metrics.totals["output_tokens"]
            ),
            "cache_read_tokens": metrics.totals["cache_read_input_tokens"],
            "raw_fraction_of_target": metrics.totals["total"] / MOTIVATING_TARGET,
            "non_cache_fraction_of_target": (
                metrics.totals["input_tokens"]
                + metrics.totals["cache_creation_input_tokens"]
                + metrics.totals["output_tokens"]
            )
            / MOTIVATING_TARGET,
            "note": "Defined in docs/token-accounting.md: raw_total sums "
            "input, cache_creation, cache_read and output across parent and "
            "agent sessions; non_cache_tokens excludes cache reads; "
            "thinking_tokens are reported separately and never added to "
            "totals. The motivating '1.5M tokens' figure is reconciled "
            "here, not assumed.",
        }
        return payload

    runs = []
    for f in sorted(Path(sessions_dir).glob("*.jsonl")):
        run = load_run(sessions_dir, f.stem)
        metrics = aggregate_metrics(run)
        runs.append(
            {"session_id": run.session_id, **metrics.to_dict()}
        )
    return {"runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(prog="audit-trace")
    sub = parser.add_subparsers(dest="command", required=True)
    report = sub.add_parser("report")
    report.add_argument(
        "--sessions-dir",
        default=str(Path.home() / ".claude" / "projects"),
        help="directory holding <session-id>.jsonl transcripts "
        "(default: ~/.claude/projects)",
    )
    report.add_argument(
        "--session-id",
        default=None,
        help="one session to analyze, including its subagents/ directory",
    )
    report.add_argument("--output", default=None, help="write JSON to this file")
    args = parser.parse_args()

    payload = run_report(Path(args.sessions_dir), args.session_id)
    text = json.dumps(payload, indent=2)
    if args.output:
        Path(args.output).write_text(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
