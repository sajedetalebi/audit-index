def _escaped_like(prefix: str) -> str:
    return (
        prefix.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def query_tree(db, snapshot_id, rel_path, depth, max_tokens) -> list[dict]:
    results: list[dict] = []
    for path, status, lang in db.conn.execute(
        "SELECT path, status, lang FROM files WHERE snapshot_id = ? "
        "AND parent_path = ? ORDER BY path",
        (snapshot_id, rel_path),
    ):
        results.append(
            {"path": path, "kind": "file", "status": status, "lang": lang}
        )

    prefix = f"{rel_path}/" if rel_path else ""
    pattern = _escaped_like(prefix) + "%"
    rows = db.conn.execute(
        "SELECT path FROM files WHERE snapshot_id = ? AND path LIKE ? ESCAPE '\\'",
        (snapshot_id, pattern),
    )
    dirs: dict[str, int] = {}
    for (path,) in rows:
        rest = path[len(prefix) :]
        if "/" not in rest:
            continue
        d = rest.split("/")[0]
        dirs[d] = dirs.get(d, 0) + 1
    for d in sorted(dirs):
        dir_path = f"{rel_path}/{d}" if rel_path else d
        direct = db.conn.execute(
            "SELECT COUNT(*) FROM files WHERE snapshot_id = ? AND parent_path = ?",
            (snapshot_id, dir_path),
        ).fetchone()[0]
        entry = {
            "path": dir_path,
            "kind": "dir",
            "child_count": direct,
            "omitted_count": dirs[d] - direct,
        }
        if depth > 1:
            entry["children"] = query_tree(
                db, snapshot_id, dir_path, depth - 1, max_tokens
            )
        results.append(entry)
    return results
