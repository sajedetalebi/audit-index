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
    return [
        {"languages": languages, "file_count": file_count},
        {
            "entrypoints": [
                {"fqn": r[2], "name": r[1], "path": r[0], "line": r[3]}
                for r in rows
            ]
        },
        {"indicators": indicators},
        {"parse_errors": parse_errors},
    ]
