from pathlib import Path

from audit_index.envelope import truncate_source
from audit_index.inventory import resolve_within


def query_source(
    db, snapshot_id, fqn, context_lines, max_tokens, continuation=None
) -> tuple[list[dict], dict | None]:
    """Original source lines around a symbol, never silently truncated.

    Returns (entries, cursor); entries include explicit {"omitted": [a, b]}
    markers. Raises KeyError when the symbol does not exist.
    """
    row = db.conn.execute(
        "SELECT f.path, s.start_line, s.end_line, snap.root FROM symbols s "
        "JOIN files f ON f.id = s.file_id JOIN snapshots snap "
        "ON snap.id = f.snapshot_id WHERE f.snapshot_id = ? AND s.fqn = ?",
        (snapshot_id, fqn),
    ).fetchone()
    if row is None:
        raise KeyError(fqn)
    path, start, end, root = row
    resolved = resolve_within(Path(root), path)
    if resolved is None:
        raise ValueError(f"path escapes repository root: {path}")
    lines = resolved.read_text(
        encoding="utf-8", errors="replace"
    ).splitlines()
    lo = max(1, start - context_lines)
    hi = min(len(lines), end + context_lines)
    if continuation and "line_no" in continuation:
        lo = max(lo, int(continuation["line_no"]))
    entries, cursor = truncate_source(lines[lo - 1 : hi], max_tokens)
    for entry in entries:
        if "line_no" in entry:
            entry["line_no"] += lo - 1
        elif "omitted" in entry:
            entry["omitted"] = [
                entry["omitted"][0] + lo - 1,
                entry["omitted"][1] + lo - 1,
            ]
    if cursor:
        cursor = {"line_no": cursor["line_no"] + lo - 1}
    return entries, cursor
