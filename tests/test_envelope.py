import json

from audit_index.envelope import (
    render_envelope,
    truncate_results,
    truncate_source,
)


def _items(n):
    return [{"i": i, "pad": "x" * 40} for i in range(n)]


def _cost(items):
    return sum(len(json.dumps(i)) for i in items) // 4 + 1


def test_truncate_results_cursor_round_trip():
    items = _items(10)
    max_tokens = _cost(items[:4])  # budget fits exactly 4 items
    kept, cursor = truncate_results(items, max_tokens)
    assert [i["i"] for i in kept] == [0, 1, 2, 3]
    assert cursor == {"offset": 4}
    rest, cursor2 = truncate_results(items[cursor["offset"] :], max_tokens)
    assert [i["i"] for i in rest] == [4, 5, 6, 7]
    assert cursor2 == {"offset": 4}
    # no gap: union of kept and rest covers items 0..7 with no overlap
    assert [i["i"] for i in kept + rest] == list(range(8))


def test_truncate_results_returns_none_cursor_when_all_fit():
    items = _items(3)
    kept, cursor = truncate_results(items, 10_000)
    assert len(kept) == 3
    assert cursor is None


def test_source_truncation_marks_omitted():
    lines = [f"line {i}" for i in range(20)]
    budget = len("line 0") // 4 + 1  # fits exactly one line
    entries, cursor = truncate_source(lines, budget)
    assert entries[0] == {"line_no": 1, "text": "line 0"}
    assert entries[1]["omitted"] == [2, 20]
    assert cursor is not None


def test_envelope_shape():
    env = render_envelope(
        query="source",
        results=[{"a": 1}],
        snapshot_id="snap1",
        max_tokens=100,
        truncated=False,
        continuation=None,
        est_tokens=7,
    )
    assert env == {
        "query": "source",
        "snapshot_id": "snap1",
        "results": [{"a": 1}],
        "meta": {
            "truncated": False,
            "continuation": None,
            "est_tokens": 7,
        },
    }
