"""Markdown report generation from a snapshot (read-only, no LLM)."""

from pathlib import Path

from audit_index.queries import overview, tree


def _entrypoints(db, snapshot_id: str, limit: int = 200):
    rows = db.conn.execute(
        "SELECT s.fqn, f.path, s.start_line FROM symbols s "
        "JOIN files f ON f.id = s.file_id WHERE f.snapshot_id = ? "
        "AND s.kind = 'entrypoint' ORDER BY s.fqn LIMIT ?",
        (snapshot_id, limit),
    )
    total = db.conn.execute(
        "SELECT COUNT(*) FROM symbols s JOIN files f ON f.id = s.file_id "
        "WHERE f.snapshot_id = ? AND s.kind = 'entrypoint'",
        (snapshot_id,),
    ).fetchone()[0]
    return list(rows), total


def _sinks(db, snapshot_id: str):
    return db.conn.execute(
        "SELECT f.path, i.detail, i.line FROM indicators i "
        "JOIN files f ON f.id = i.file_id WHERE f.snapshot_id = ? "
        "AND i.kind = 'dangerous_sink' ORDER BY f.path, i.line",
        (snapshot_id,),
    ).fetchall()


def _parse_errors(db, snapshot_id: str, limit: int = 50):
    rows = db.conn.execute(
        "SELECT f.path, e.message, e.start_byte FROM parse_errors e "
        "JOIN files f ON f.id = e.file_id WHERE f.snapshot_id = ? "
        "ORDER BY f.path LIMIT ?",
        (snapshot_id, limit),
    )
    total = db.conn.execute(
        "SELECT COUNT(*) FROM parse_errors e JOIN files f ON f.id = e.file_id "
        "WHERE f.snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()[0]
    return list(rows), total


def write_report(db, snapshot_id: str, out_dir: Path, max_tokens: int) -> Path:
    """Write REPORT.md summarizing the snapshot. Read-only; bounded."""
    out_dir.mkdir(parents=True, exist_ok=True)
    snap = db.conn.execute(
        "SELECT root, created_at, parser_version FROM snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    root, created_at, parser_version = snap
    ov = overview.query_overview(db, snapshot_id, max_tokens)
    languages = next(x for x in ov if "languages" in x)
    entry_section = next(x for x in ov if "entrypoints" in x)
    indicators = next(x for x in ov if "indicators" in x)
    parse_errors = next(x for x in ov if "parse_errors" in x)
    entries, _ = tree.query_tree(db, snapshot_id, "", 1, max_tokens)

    entry_rows, entry_total = _entrypoints(db, snapshot_id)
    sink_rows = _sinks(db, snapshot_id)
    error_rows, error_total = _parse_errors(db, snapshot_id)

    lines = [
        "# audit-index report",
        "",
        f"- Target: `{root}`",
        f"- Snapshot: `{snapshot_id}` (created {created_at}, "
        f"parser v{parser_version})",
        f"- Files indexed: {languages['file_count']}",
        "",
        "## Languages",
        "",
        "| Language | Files |",
        "|---|---|",
    ]
    for lang, count in sorted(languages["languages"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| {lang} | {count} |")
    lines += [
        "",
        f"## Entry points ({len(entry_rows)} shown of {entry_total})",
        "",
        "| Symbol | File | Line |",
        "|---|---|---|",
    ]
    for fqn, path, line in entry_rows:
        lines.append(f"| `{fqn}` | `{path}` | {line} |")
    lines += [
        "",
        "## Indicators",
        "",
        f"- Controller annotations: "
        f"{indicators.get('controller_annotation', 0)}",
        f"- Authorization annotations: "
        f"{indicators.get('auth_annotation', 0)}",
        f"- Dangerous sinks: {len(sink_rows)}",
        "",
        "## Dangerous sinks",
        "",
        "| File | Sink | Line |",
        "|---|---|---|",
    ]
    for path, detail, line in sink_rows:
        lines.append(f"| `{path}` | {detail} | {line} |")
    lines += [
        "",
        f"## Parse errors ({len(error_rows)} shown of {error_total})",
        "",
        "| File | Message | Byte |",
        "|---|---|---|",
    ]
    for path, message, byte in error_rows:
        lines.append(f"| `{path}` | {message} | {byte} |")
    lines += [
        "",
        "## Tree (top level)",
        "",
        "| Path | Kind | Children | Omitted |",
        "|---|---|---|---|",
    ]
    for e in entries:
        lines.append(
            f"| `{e['path']}` | {e['kind']} | {e.get('child_count', '-')} "
            f"| {e.get('omitted_count', '-')} |"
        )
    lines += [
        "",
        "## Notes",
        "",
        "- Extraction is syntactic (Tree-sitter): no resolved call graph, no "
        "taint analysis. This report is an index view, not a security "
        "clearance — it never replaces reading original source.",
        f"- Parse errors: {parse_errors} total (see table, capped at 50).",
    ]
    path = out_dir / "REPORT.md"
    path.write_text("\n".join(lines) + "\n")
    return path
