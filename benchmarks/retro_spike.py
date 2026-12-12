"""Retro-process the spike runs into matrix records (zero new tokens).

The spike's Cloudflare run (quick, budget 8) is a valid variant-B data
point; the BugHunter spike run is the BH x1 arm. Both already have
output dirs and transcripts on disk — this only computes metrics and
adjudication over them.

Usage: retro_spike.py --runs-dir DIR
"""

import argparse
import json
import sys

from pathlib import Path

from benchmarks.harness.adjudicate import match_findings
from benchmarks.harness.findings import extract_findings
from benchmarks.harness.labels import load_labels
from benchmarks.harness.metrics import benchmark_metrics
from benchmarks.harness.runner import RunOutcome

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"
SPIKE = Path(__file__).resolve().parent / "spike"

SPIKE_RUNS = {
    "B-spike": {
        "variant": "B",
        "skill": "cloudflare",
        "profile": "quick",
        "budget": 8,
        "duration_sec": 1727,
        "output": SPIKE / "output",
        # claude -p writes the parent transcript at the project-dir root
        # and agent transcripts under <session-id>/subagents/.
        "project": (
            Path.home()
            / ".claude"
            / "projects"
            / "-private-var-folders-xr-m9rgjh0d6bg04gmkc0k-1pdh0000gn-T-tmp-8z22rrWPdb-fixture"
        ),
        "session_id": "10c82c05-0c9e-4bd0-821d-9c097bf94e05",
    },
    "BH-spike": {
        "variant": "BH",
        "skill": "bughunter",
        "profile": "",
        "budget": 20,
        "duration_sec": 903,
        "output": SPIKE / "output-bh",
        "project": (
            Path.home()
            / ".claude"
            / "projects"
            / "-private-var-folders-xr-m9rgjh0d6bg04gmkc0k-1pdh0000gn-T-tmp-8z22rrWPdb-fixture"
        ),
        "session_id": "97e95ee5-3d28-4341-8b00-9e83af390f13",
    },
}


def _transcripts(cfg: dict) -> list[Path]:
    paths = [cfg["project"] / f"{cfg['session_id']}.jsonl"]
    sub = cfg["project"] / cfg["session_id"] / "subagents"
    if sub.is_dir():
        paths += sorted(sub.glob("*.jsonl"))
    return [p for p in paths if p.is_file()]


def main() -> int:
    parser = argparse.ArgumentParser(prog="retro_spike")
    parser.add_argument("--runs-dir", type=Path, required=True)
    args = parser.parse_args()

    labels = load_labels(FIXTURE / "LABELS.md")
    for run_id, cfg in SPIKE_RUNS.items():
        transcripts = _transcripts(cfg)
        if not transcripts:
            print(f"{run_id}: no transcripts found — skipped")
            continue
        outcome = RunOutcome(
            failed=False,
            exit_code=0,
            duration_sec=cfg["duration_sec"],
            output_dir=cfg["output"],
            transcript_paths=transcripts,
            stdout_tail="",
        )
        findings = extract_findings(cfg["output"], cfg["skill"])
        adjudication = (
            match_findings(findings, labels) if findings is not None else None
        )
        metrics = benchmark_metrics(
            outcome,
            adjudication,
            run_id=run_id,
            variant=cfg["variant"],
        )
        record = {
            "run_id": run_id,
            "variant": cfg["variant"],
            "skill": cfg["skill"],
            "profile": cfg["profile"],
            "budget": cfg["budget"],
            "retro": True,
            "metrics": metrics,
            "adjudication": {
                "tp": adjudication.tp if adjudication else None,
                "fp": adjudication.fp if adjudication else None,
                "fn": adjudication.fn if adjudication else None,
                "disputed": adjudication.disputed if adjudication else None,
            },
            "findings_extracted": len(findings) if findings is not None else None,
        }
        out = args.runs_dir / f"{run_id}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, indent=2))
        print(f"{run_id}: wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
