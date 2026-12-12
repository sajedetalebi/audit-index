import json

from audit_index.envelope import estimate_tokens, truncate_results


def query_overview(db, snapshot_id, max_tokens) -> list[dict]:
    languages = dict(
        db.conn.execute(
            "SELECT lang, COUNT(*) FROM files WHERE snapshot_id = ? "
            "AND lang IS NOT NULL GROUP BY lang",
            (snapshot_id,),
        )
    )
    file_count = db.conn.execute(
        "SELECT COUNT(*) FROM files WHERE snapshot_id = ?", (snapshot_id,)
    ).fetchone()[0]
    rows = db.conn.execute(
        "SELECT f.path, s.name, s.fqn, s.start_line FROM symbols s "
        "JOIN files f ON f.id = s.file_id WHERE f.snapshot_id = ? "
        "AND s.kind = 'entrypoint' ORDER BY s.fqn",
        (snapshot_id,),
    )
    entrypoint_entries = [
        {"fqn": r[2], "name": r[1], "path": r[0], "line": r[3]} for r in rows
    ]
    indicators = dict(
        db.conn.execute(
            "SELECT i.kind, COUNT(*) FROM indicators i JOIN files f "
            "ON f.id = i.file_id WHERE f.snapshot_id = ? GROUP BY i.kind",
            (snapshot_id,),
        )
    )
    parse_errors = db.conn.execute(
        "SELECT COUNT(*) FROM parse_errors e JOIN files f ON f.id = e.file_id "
        "WHERE f.snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()[0]

    fixed_items = [
        {"languages": languages, "file_count": file_count},
        {"indicators": indicators},
        {"parse_errors": parse_errors},
    ]
    fixed_cost = sum(
        estimate_tokens(json.dumps(item, sort_keys=True)) for item in fixed_items
    )
    # Bound the entrypoint section to whatever budget the fixed sections
    # leave, so the assembled overview always fits --max-tokens as a whole.
    entry_budget = max(1, max_tokens - fixed_cost)
    kept_entrypoints, _ = truncate_results(entrypoint_entries, entry_budget)

    return [
        fixed_items[0],
        {
            "entrypoints": kept_entrypoints,
            "entrypoints_total": len(entrypoint_entries),
            "entrypoints_truncated": len(kept_entrypoints)
            < len(entrypoint_entries),
        },
        fixed_items[1],
        fixed_items[2],
    ]
