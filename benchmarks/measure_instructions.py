"""Measure skill-instruction share across a full run (parent + agents).

Usage: measure_instructions.py --sessions-dir DIR --session-id ID
       --skills-dir DIR [--output FILE.json]
"""

import argparse
import json
import sys

from pathlib import Path

from audit_trace.transcript import load_run
from benchmarks.harness.instr_overhead import measure_instruction_share


def load_skills(skills_dir: Path) -> dict[str, str]:
    return {
        p.name: p.read_text(errors="replace")
        for p in sorted(skills_dir.glob("*.md"))
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="measure_instructions")
    parser.add_argument("--sessions-dir", type=Path, required=True)
    parser.add_argument("--session-id", type=str, required=True)
    parser.add_argument("--skills-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    skills = load_skills(args.skills_dir)
    run = load_run(args.sessions_dir, args.session_id)
    sessions = [run.parent] + sorted(run.agents.values(), key=lambda s: s.session_id)
    results = [measure_instruction_share(s, skills) for s in sessions]

    totals = {
        "sessions": len(results),
        "matched_bytes": sum(r["matched_bytes"] for r in results),
        "total_user_bytes": sum(r["total_user_bytes"] for r in results),
        "cache_read_instruction_estimate": sum(
            r["cache_read_instruction_estimate"] for r in results
        ),
    }
    payload = {"totals": totals, "per_session": results}
    if args.output:
        args.output.write_text(json.dumps(payload, indent=2))
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
