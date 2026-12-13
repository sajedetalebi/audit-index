import json

from pathlib import Path

from audit_trace.metrics import aggregate_metrics
from audit_trace.transcript import load_run

DATA = Path(__file__).resolve().parent / "data" / "trace"


def _run():
    return load_run(DATA, "parent")


def test_usage_totals():
    m = aggregate_metrics(_run())
    assert m.totals["input_tokens"] == 335  # 300 + 10 + 20 + 5
    assert m.totals["cache_creation_input_tokens"] == 0
    assert m.totals["cache_read_input_tokens"] == 150
    assert m.totals["output_tokens"] == 86  # 75 + 5 + 5 + 1
    assert m.totals["thinking_tokens"] == 33  # 30 + 1 + 2 + 0
    assert m.totals["total"] == 571  # 335 + 0 + 150 + 86, no double counting


def test_run_links_subagents():
    run = _run()
    assert set(run.agents.keys()) == {"a0001", "b0002"}
    assert [p.name for p in run.unmatched_agent_files] == ["agent-x9999.jsonl"]


def test_read_events_extracted():
    m = aggregate_metrics(_run())
    r = m.read_summary
    assert r["total_read_events"] == 3
    assert r["unique_files"] == 2
    assert r["repeated_read_events"] == 1
    assert r["per_file"]["src/a.kt"] == 2
    assert r["per_file"]["src/b.kt"] == 1


def test_report_json_shape():
    m = aggregate_metrics(_run())
    payload = json.loads(json.dumps(m.to_dict()))
    assert set(payload.keys()) == {"sessions", "totals", "read_summary"}
    assert set(payload["read_summary"].keys()) == {
        "unique_files",
        "total_read_events",
        "repeated_read_events",
        "per_file",
    }
    assert "parent" in payload["sessions"]
    assert "a0001" in payload["sessions"]


def test_reconciliation_payload_breaks_down_totals():
    from audit_trace.cli import run_report

    payload = run_report(DATA, "parent")
    rec = payload["motivating_figure_reconciliation"]
    assert rec["raw_total"] == 571
    assert rec["non_cache_tokens"] == 421  # 335 + 0 + 86, no cache reads
    assert rec["cache_read_tokens"] == 150
    assert rec["raw_fraction_of_target"] == 571 / 1_500_000
    assert rec["non_cache_fraction_of_target"] == 421 / 1_500_000
    # thinking tokens are reported separately and never enter either total
    assert "thinking_tokens" not in rec
    assert 33 not in (rec["raw_total"], rec["non_cache_tokens"])
