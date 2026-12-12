def _edges_from(db, snapshot_id, ref, direction):
    if direction == "out":
        where, params = "from_ref = ?", (snapshot_id, ref)
    elif direction == "in":
        where, params = "to_ref = ?", (snapshot_id, ref)
    else:
        where, params = "from_ref = ? OR to_ref = ?", (snapshot_id, ref, ref)
    return db.conn.execute(
        f"SELECT from_ref, to_ref, kind, confidence, method, location "
        f"FROM edges WHERE snapshot_id = ? AND {where} ORDER BY kind, to_ref",
        params,
    )


def query_neighbors(db, snapshot_id, fqn, direction, depth, max_tokens) -> list[dict]:
    start = f"symbol:{fqn}"
    results: list[dict] = []
    frontier = {start}
    seen = {start}
    for d in range(1, depth + 1):
        nxt = set()
        for ref in sorted(frontier):
            for from_ref, to_ref, kind, confidence, method, location in _edges_from(
                db, snapshot_id, ref, direction
            ):
                other = to_ref if from_ref == ref else from_ref
                results.append(
                    {
                        "from_ref": from_ref,
                        "to_ref": to_ref,
                        "kind": kind,
                        "confidence": confidence,
                        "method": method,
                        "location": location,
                        "depth": d,
                    }
                )
                if other not in seen:
                    seen.add(other)
                    nxt.add(other)
        frontier = nxt
        if not frontier:
            break
    return results
