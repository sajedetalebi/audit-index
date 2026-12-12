import subprocess


def query_affected(db, snapshot_id, base, head, max_tokens) -> list[dict] | None:
    """Symbols in files changed between two git refs. Returns None when git
    cannot produce the diff (caller emits the error)."""
    root = db.conn.execute(
        "SELECT root FROM snapshots WHERE id = ?", (snapshot_id,)
    ).fetchone()[0]
    result = subprocess.run(
        ["git", "-C", root, "diff", "--name-only", f"{base}..{head}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    changed = [line for line in result.stdout.splitlines() if line]
    results = []
    for path in changed:
        fqns = [
            r[0]
            for r in db.conn.execute(
                "SELECT s.fqn FROM symbols s JOIN files f ON f.id = s.file_id "
                "WHERE f.snapshot_id = ? AND f.path = ? ORDER BY s.fqn",
                (snapshot_id, path),
            )
        ]
        entry: dict = {"path": path, "symbol_fqns": fqns}
        if not fqns:
            entry["note"] = "no symbols in snapshot"
        results.append(entry)
    return results
