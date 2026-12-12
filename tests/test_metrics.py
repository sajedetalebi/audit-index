import json

from pathlib import Path

from benchmarks.harness.metrics import benchmark_metrics, compare_runs
from benchmarks.harness.runner import RunOutcome


def _transcript(path: Path, sidechain=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = [
        {
            "type": "assistant",
            "sessionId": "s",
            "message": {
                "model": "deepseek-v4-pro",
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "b1",
                        "name": "Bash",
                        "input": {"command": "audit-index overview --db x"},
                    },
                    {
                        "type": "tool_use",
                        "id": "b2",
                        "name": "Bash",
                        "input": {"command": "ls -la"},
                    },
                    {
                        "type": "tool_use",
                        "id": "r1",
                        "name": "Read",
                        "input": {"file_path": "src/a.kt", "offset": 1, "limit": 10},
                    },
                ],
                "usage": {
                    "input_tokens": 100,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 50,
                    "output_tokens": 25,
                    "output_tokens_details": {"thinking_tokens": 10},
                },
            },
        }
    ]
    if sidechain:
        content[0]["isSidechain"] = True
        content[0]["agentId"] = "agent-1"
    path.write_text("\n".join(json.dumps(m) for m in content))


def _outcome(tmp_path, failed=False):
    return RunOutcome(
        failed=failed,
        exit_code=1 if failed else 0,
        duration_sec=10.0,
        output_dir=tmp_path / "out",
        transcript_paths=[tmp_path / "s.jsonl"],
        stdout_tail="",
    )


def test_failed_run_metrics_unavailable(tmp_path):
    m = benchmark_metrics(
        _outcome(tmp_path, failed=True),
        None,
        run_id="r1",
        variant="A",
    )
    for key in (
        "input_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "output_tokens",
        "thinking_tokens",
        "total_tokens",
        "billed_cost",
    ):
        assert m[key] == "unavailable", key
    assert m["tp"] is None and m["fp"] is None and m["fn"] is None


def test_index_query_count(tmp_path):
    t = tmp_path / "s.jsonl"
    _transcript(t)
    m = benchmark_metrics(
        _outcome(tmp_path),
        None,
        run_id="r1",
        variant="D",
    )
    assert m["index_query_count"] == 1
    assert m["tool_calls"] == 3
    assert m["unique_files_read"] == 1
    assert m["input_tokens"] == 100
    assert m["total_tokens"] == 175  # 100 + 0 + 50 + 25


def test_billed_cost_and_indexing_unavailable_when_unknown(tmp_path):
    t = tmp_path / "s.jsonl"
    _transcript(t)
    m = benchmark_metrics(
        _outcome(tmp_path),
        None,
        run_id="r1",
        variant="A",
    )
    assert m["billed_cost"] == "unavailable"
    assert m["indexing_time_sec"] == "unavailable"


def _metric(variant, total, input_tokens, tp, fp, fn):
    return {
        "variant": variant,
        "total_tokens": total,
        "input_tokens": input_tokens,
        "tp": [f"t{i}" for i in range(tp)],
        "fp": [f"f{i}" for i in range(fp)],
        "fn": [f"n{i}" for i in range(fn)],
        "severity_tp": {"critical": tp},
    }


def test_compare_arithmetic():
    runs = (
        [_metric("A", 1000, 500, 2, 1, 1), _metric("A", 1100, 550, 2, 1, 1), _metric("A", 900, 450, 2, 1, 1)]
        + [_metric("D", 500, 250, 2, 1, 1), _metric("D", 550, 275, 2, 1, 1), _metric("D", 450, 225, 2, 1, 1)]
    )
    c = compare_runs(runs)
    d = c["variants"]["D"]
    assert d["total_reduction_vs_A"] == 0.5
    assert d["input_reduction_vs_A"] == 0.5
    assert d["recall"] == 2 / 3
    assert d["precision"] == 2 / 3
    assert d["n"] == 3


def test_compare_marks_small_samples():
    runs = [
        _metric("A", 1000, 500, 2, 1, 1),
        _metric("D", 500, 250, 2, 1, 1),
    ]
    c = compare_runs(runs)
    assert any("sample" in n.lower() for n in c["notes"])


def test_cache_read_per_minute_reported(tmp_path):
    t = tmp_path / "s.jsonl"
    _transcript(t)
    m = benchmark_metrics(
        _outcome(tmp_path),
        None,
        run_id="r1",
        variant="A",
    )
    # duration 10s, cache_read 50 -> 300 per minute
    assert m["cache_read_per_minute"] == 300


def test_coverage_gaps_list_ledger(tmp_path):
    t = tmp_path / "s.jsonl"
    _transcript(t)
    outcome = _outcome(tmp_path)
    outcome.output_dir.mkdir(parents=True, exist_ok=True)
    (outcome.output_dir / "coverage-ledger.json").write_text(
        json.dumps(
            [
                {"status": "covered"},
                {"status": "deferred", "reason": "budget_cannot_reserve"},
                {"status": "uncovered"},
            ]
        )
    )
    m = benchmark_metrics(outcome, None, run_id="r1", variant="A")
    assert m["coverage_gaps"] == 2


def test_budget_stops_incomplete_run(tmp_path):
    t = tmp_path / "s.jsonl"
    _transcript(t)
    outcome = _outcome(tmp_path)
    outcome.output_dir.mkdir(parents=True, exist_ok=True)
    (outcome.output_dir / "run-metadata.json").write_text(
        json.dumps({"run_status": "incomplete", "budget": 8})
    )
    m = benchmark_metrics(outcome, None, run_id="r1", variant="A")
    assert m["budget_stops"] == 1
