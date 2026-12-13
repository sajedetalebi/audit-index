def query_search(db, snapshot_id, kind, q, max_tokens) -> list[dict]:
    if kind == "indicator":
        return [
            {"path": r[0], "kind": r[1], "detail": r[2], "line": r[3]}
            for r in db.conn.execute(
                "SELECT f.path, i.kind, i.detail, i.line FROM indicators i "
                "JOIN files f ON f.id = i.file_id WHERE f.snapshot_id = ? "
                "ORDER BY f.path",
                (snapshot_id,),
            )
        ]
    if kind == "bean":
        rows = db.conn.execute(
            "SELECT DISTINCT substr(to_ref, 6) FROM edges "
            "WHERE snapshot_id = ? AND kind = 'declares_bean' ORDER BY 1",
            (snapshot_id,),
        )
        return [{"bean": r[0]} for r in rows]
    if kind == "entrypoint":
        kind_filter = "AND s.kind = 'entrypoint'"
    elif kind == "symbol":
        kind_filter = (
            "AND s.kind IN ('class','interface','enum','method','function',"
            "'entrypoint')"
        )
    else:
        raise ValueError(f"unknown search kind: {kind}")
    sql = (
        "SELECT f.path, s.name, s.fqn, s.start_line, s.kind FROM symbols s "
        f"JOIN files f ON f.id = s.file_id WHERE f.snapshot_id = ? {kind_filter}"
    )
    params: tuple = (snapshot_id,)
    if q:
        sql += " AND (s.name LIKE ? OR s.fqn LIKE ?)"
        params += (f"%{q}%", f"%{q}%")
    sql += " ORDER BY s.fqn"
    return [
        {"path": r[0], "name": r[1], "fqn": r[2], "line": r[3], "kind": r[4]}
        for r in db.conn.execute(sql, params)
    ]
