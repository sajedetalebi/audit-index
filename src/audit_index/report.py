"""Markdown report generation from a snapshot (read-only, no LLM).

The report's headline is a prioritized issues list derived from the
index's syntactic indicators. Every issue carries a verification note:
the index is a map, never a verdict.
"""

from pathlib import Path

from audit_index.queries import overview, tree

PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _unguarded_controllers(db, snapshot_id: str):
    return db.conn.execute(
        "SELECT f.path, ctrl.line FROM "
        "(SELECT file_id, MIN(line) AS line FROM indicators "
        "WHERE kind = 'controller_annotation' GROUP BY file_id) ctrl "
        "JOIN files f ON f.id = ctrl.file_id "
        "LEFT JOIN (SELECT file_id, COUNT(*) AS cnt FROM indicators "
        "WHERE kind = 'auth_annotation' GROUP BY file_id) auth "
        "ON auth.file_id = f.id "
        "WHERE f.snapshot_id = ? AND COALESCE(auth.cnt, 0) = 0 "
        "ORDER BY f.path",
        (snapshot_id,),
    ).fetchall()


def _sink_and_secret_rows(db, snapshot_id: str):
    return db.conn.execute(
        "SELECT f.path, i.kind, i.detail, i.line FROM indicators i "
        "JOIN files f ON f.id = i.file_id WHERE f.snapshot_id = ? "
        "AND i.kind IN ('dangerous_sink', 'hardcoded_secret') "
        "ORDER BY f.path, i.line",
        (snapshot_id,),
    ).fetchall()


def _parse_error_rows(db, snapshot_id: str):
    return db.conn.execute(
        "SELECT f.path, COUNT(*) FROM parse_errors e "
        "JOIN files f ON f.id = e.file_id WHERE f.snapshot_id = ? "
        "GROUP BY f.path ORDER BY f.path",
        (snapshot_id,),
    ).fetchall()


def _issues(db, snapshot_id: str) -> list[dict]:
    issues: list[dict] = []
    for path, line in _unguarded_controllers(db, snapshot_id):
        issues.append(
            {
                "priority": "high",
                "title": "Controller without visible authorization annotation",
                "file": path,
                "line": line,
                "note": "authorization may be enforced by filters/config "
                "elsewhere — Verify in source",
            }
        )
    for path, kind, detail, line in _sink_and_secret_rows(db, snapshot_id):
        if kind == "hardcoded_secret":
            issues.append(
                {
                    "priority": "critical",
                    "title": "Hardcoded secret match in source",
                    "file": path,
                    "line": line,
                    "note": "literal credential-like assignment — Verify in source",
                }
            )
        else:
            issues.append(
                {
                    "priority": "high",
                    "title": f"Dangerous sink: {detail}",
                    "file": path,
                    "line": line,
                    "note": "syntactic sink match, not a resolved call — Verify in source",
                }
            )
    for path, count in _parse_error_rows(db, snapshot_id):
        issues.append(
            {
                "priority": "low",
                "title": f"{count} parse error(s) — file not fully indexed",
                "file": path,
                "line": "-",
                "note": "read the original file directly — Verify in source",
            }
        )
    issues.sort(
        key=lambda i: (PRIORITY_ORDER[i["priority"]], i["file"], str(i["line"]))
    )
    for n, issue in enumerate(issues, start=1):
        issue["id"] = f"I-{n:02d}"
    return issues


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


def write_report(db, snapshot_id: str, out_dir: Path, max_tokens: int) -> Path:
    """Write REPORT.md: prioritized issues, then the index analysis."""
    out_dir.mkdir(parents=True, exist_ok=True)
    snap = db.conn.execute(
        "SELECT root, created_at, parser_version FROM snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    root, created_at, parser_version = snap
    ov = overview.query_overview(db, snapshot_id, max_tokens)
    languages = next(x for x in ov if "languages" in x)
    entry_section = next(x for x in ov if "entrypoints" in x)
    indicator_item = next(x for x in ov if "indicators" in x)
    indicators = indicator_item["indicators"]
    parse_item = next(x for x in ov if "parse_errors" in x)
    parse_errors = parse_item["parse_errors"]
    tree_entries, _ = tree.query_tree(db, snapshot_id, "", 1, max_tokens)

    issues = _issues(db, snapshot_id)
    entry_rows, entry_total = _entrypoints(db, snapshot_id)

    lines = [
        "# audit-index report",
        "",
        f"- Target: `{root}`",
        f"- Snapshot: `{snapshot_id}` (created {created_at}, "
        f"parser v{parser_version})",
        f"- Files indexed: {languages['file_count']}",
        "",
        f"## Issues ({len(issues)})",
        "",
        "| # | Priority | Issue | File | Line |",
        "|---|---|---|---|---|",
    ]
    for issue in issues:
        lines.append(
            f"| {issue['id']} | {issue['priority']} | {issue['title']} — "
            f"{issue['note']} | `{issue['file']}` | {issue['line']} |"
        )
    lines += [
        "",
        "## Analysis",
        "",
        "### Languages",
        "",
        "| Language | Files |",
        "|---|---|",
    ]
    for lang, count in sorted(
        languages["languages"].items(), key=lambda kv: -kv[1]
    ):
        lines.append(f"| {lang} | {count} |")
    lines += [
        "",
        "### Indicator counts",
        "",
        f"- Controller annotations: "
        f"{indicators.get('controller_annotation', 0)}",
        f"- Authorization annotations: "
        f"{indicators.get('auth_annotation', 0)}",
        f"- Dangerous sinks: {indicators.get('dangerous_sink', 0)}",
        f"- Hardcoded-secret matches: "
        f"{indicators.get('hardcoded_secret', 0)}",
        "",
        f"### Entry points ({len(entry_rows)} shown of {entry_total})",
        "",
        "| Symbol | File | Line |",
        "|---|---|---|",
    ]
    for fqn, path, line in entry_rows:
        lines.append(f"| `{fqn}` | `{path}` | {line} |")
    lines += [
        "",
        "### Tree (top level)",
        "",
        "| Path | Kind | Children | Omitted |",
        "|---|---|---|---|",
    ]
    for e in tree_entries:
        lines.append(
            f"| `{e['path']}` | {e['kind']} | {e.get('child_count', '-')} "
            f"| {e.get('omitted_count', '-')} |"
        )
    lines += [
        "",
        f"## Parse errors ({parse_errors} total)",
        "",
        "Every issue above is a syntactic index observation, not a "
        "confirmed finding: read the original source to establish or "
        "refute it. Indexing is never security clearance.",
    ]
    path = out_dir / "REPORT.md"
    path.write_text("\n".join(lines) + "\n")
    return path
