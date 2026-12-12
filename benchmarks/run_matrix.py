"""One matrix run end-to-end: run_one + metrics + adjudication -> run.json.

Usage: run_matrix.py --variant A|B|C|D|BH --runs-dir DIR
       [--claude CMD] [--timeout-sec N] [--permission-mode MODE]

Live runs pass --permission-mode bypassPermissions only with explicit
user sign-off (design §7).
"""

import argparse
import json
import sys
import time

from pathlib import Path

from benchmarks.harness.adjudicate import match_findings
from benchmarks.harness.config import VARIANT_SPECS
from benchmarks.harness.findings import extract_findings
from benchmarks.harness.labels import load_labels
from benchmarks.harness.metrics import benchmark_metrics
from benchmarks.harness.runner import run_one

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"


def main() -> int:
    parser = argparse.ArgumentParser(prog="run_matrix")
    parser.add_argument("--variant", choices=sorted(VARIANT_SPECS), required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--claude", default="claude")
    parser.add_argument("--timeout-sec", type=int, default=5400)
    parser.add_argument("--permission-mode", default="default")
    args = parser.parse_args()

    spec = VARIANT_SPECS[args.variant]
    run_id = f"{args.variant}-{int(time.time())}"
    scratch = args.runs_dir / run_id
    scratch.mkdir(parents=True, exist_ok=True)

    print(f"=== run {args.variant} ({run_id}) ===")
    start = time.monotonic()
    outcome = run_one(
        spec,
        FIXTURE,
        scratch,
        args.claude,
        timeout_sec=args.timeout_sec,
        permission_mode=args.permission_mode,
    )
    wall = time.monotonic() - start

    findings = extract_findings(outcome.output_dir, spec.skill)
    labels = load_labels(FIXTURE / "LABELS.md")
    adjudication = (
        match_findings(findings, labels) if findings is not None else None
    )
    metrics = benchmark_metrics(
        outcome,
        adjudication,
        run_id=run_id,
        variant=args.variant,
        indexing_time_sec=outcome.indexing_time_sec,
    )
    record = {
        "run_id": run_id,
        "variant": args.variant,
        "skill": spec.skill,
        "profile": spec.profile,
        "budget": spec.budget,
        "permission_mode": args.permission_mode,
        "wall_clock_sec": round(wall, 1),
        "metrics": metrics,
        "adjudication": {
            "tp": adjudication.tp if adjudication else None,
            "fp": adjudication.fp if adjudication else None,
            "fn": adjudication.fn if adjudication else None,
            "disputed": adjudication.disputed if adjudication else None,
        },
        "findings_extracted": len(findings) if findings is not None else None,
    }
    (args.runs_dir / f"{run_id}.json").write_text(
        json.dumps(record, indent=2)
    )
    print(json.dumps(record, indent=2))
    return 0 if not outcome.failed else 1


if __name__ == "__main__":
    sys.exit(main())
