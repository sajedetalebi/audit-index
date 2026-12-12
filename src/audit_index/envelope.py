import json

from audit_index.tokenize import estimate_tokens


def _item_cost(item: dict) -> int:
    return estimate_tokens(json.dumps(item, sort_keys=True))


def truncate_results(items: list[dict], max_tokens: int) -> tuple[list[dict], dict | None]:
    """Keep the largest prefix of items whose summed cost fits max_tokens.

    Always keeps at least one item so a tiny budget never yields a silent
    empty result. Returns (kept, cursor) where cursor={"offset": len(kept)}
    or None when everything fit.
    """
    kept: list[dict] = []
    used = 0
    for item in items:
        cost = _item_cost(item)
        if kept and used + cost > max_tokens:
            break
        kept.append(item)
        used += cost
    cursor = {"offset": len(kept)} if len(kept) < len(items) else None
    return kept, cursor


def truncate_source(lines: list[str], max_tokens: int) -> tuple[list[dict], dict | None]:
    """Return line-numbered entries within budget; omissions are explicit.

    When lines are cut, an {"omitted": [start, end]} marker (1-based,
    inclusive) names the missing range — never a silent drop. The cursor
    carries the next line number for continuation.
    """
    entries: list[dict] = []
    used = 0
    i = 0
    while i < len(lines):
        cost = estimate_tokens(lines[i])
        if entries and used + cost > max_tokens:
            break
        entries.append({"line_no": i + 1, "text": lines[i]})
        used += cost
        i += 1
    cursor = None
    if i < len(lines):
        entries.append({"omitted": [i + 1, len(lines)]})
        cursor = {"line_no": i + 1}
    return entries, cursor


def render_envelope(
    query: str,
    results: list[dict],
    *,
    snapshot_id: str | None,
    max_tokens: int,
    truncated: bool,
    continuation: dict | None,
    est_tokens: int,
) -> dict:
    return {
        "query": query,
        "snapshot_id": snapshot_id,
        "results": results,
        "meta": {
            "truncated": truncated,
            "continuation": continuation,
            "est_tokens": est_tokens,
        },
    }
