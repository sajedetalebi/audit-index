import argparse
import hashlib
import json
import sys

from pathlib import Path

from audit_index.db import Database
from audit_index.envelope import estimate_tokens, render_envelope, truncate_results
from audit_index.inventory import resolve_within
from audit_index.queries import affected, neighbors, overview, search, source, tree
from audit_index.report import write_report


def _default_db(root: Path | None) -> Path:
    base = Path.home() / ".cache" / "audit-index"
    if root is not None:
        h = hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]
        return base / f"{h}.db"
    return base / "default.db"


def _fail(message: str) -> None:
    print(json.dumps({"error": message}))
    sys.exit(1)


def _emit(
    query: str,
    results: list[dict],
    snap: str,
    max_tokens: int,
    continuation: dict | None = None,
    force_truncated: bool = False,
) -> None:
    base_offset = 0
    if continuation and isinstance(continuation, dict) and "offset" in continuation:
        base_offset = int(continuation["offset"])
        results = results[base_offset:]
    kept, cursor = truncate_results(results, max_tokens)
    if cursor is not None:
        # cursors are absolute: they accumulate across continuation calls
        cursor = {"offset": base_offset + cursor["offset"]}
    oversized = any(
        estimate_tokens(json.dumps(i, sort_keys=True)) > max_tokens for i in kept
    )
    truncated = cursor is not None or oversized or force_truncated
    est = sum(estimate_tokens(json.dumps(i, sort_keys=True)) for i in kept)
    print(
        json.dumps(
            render_envelope(
                query,
                kept,
                snapshot_id=snap,
                max_tokens=max_tokens,
                truncated=truncated,
                continuation=cursor,
                est_tokens=est,
            )
        )
    )


def _parse_continuation(args) -> dict | None:
    if not getattr(args, "continuation", None):
        return None
    try:
        parsed = json.loads(args.continuation)
    except json.JSONDecodeError:
        _fail("--continuation must be JSON")
    if not isinstance(parsed, dict) or "offset" not in parsed:
        _fail('--continuation must be an object with an "offset" key')
    return parsed


def _open_db(args) -> tuple[Database, str, str]:
    db_path = args.db or _default_db(getattr(args, "root", None))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = Database(db_path)
    snap = db.latest_snapshot_id()
    if snap is None:
        db.close()
        _fail("no snapshot found; run 'audit-index build --root PATH' first")
    root = db.conn.execute(
        "SELECT root FROM snapshots WHERE id = ?", (snap,)
    ).fetchone()[0]
    return db, snap, root


def _cmd_build(args) -> None:
    if not args.root.is_dir():
        _fail(f"root is not a directory: {args.root}")
    db = Database(args.db or _default_db(args.root))
    try:
        snap = db.rebuild(args.root)
        count = db.conn.execute(
            "SELECT file_count FROM snapshots WHERE id = ?", (snap,)
        ).fetchone()[0]
    finally:
        db.close()
    _emit(
        "build",
        [{"snapshot_id": snap, "file_count": count}],
        snap,
        args.max_tokens,
    )


def _cmd_overview(args) -> None:
    db, snap, _root = _open_db(args)
    try:
        _emit("overview", overview.query_overview(db, snap, args.max_tokens), snap, args.max_tokens, _parse_continuation(args))
    finally:
        db.close()


def _cmd_tree(args) -> None:
    db, snap, root = _open_db(args)
    try:
        if resolve_within(Path(root), args.path) is None:
            _fail(f"path escapes repository root: {args.path}")
        results, truncated = tree.query_tree(
            db, snap, args.path, args.depth, args.max_tokens
        )
        _emit(
            "tree",
            results,
            snap,
            args.max_tokens,
            _parse_continuation(args),
            force_truncated=truncated,
        )
    finally:
        db.close()


def _cmd_search(args) -> None:
    db, snap, _root = _open_db(args)
    try:
        try:
            results = search.query_search(db, snap, args.kind, args.query, args.max_tokens)
        except ValueError as exc:
            _fail(str(exc))
        _emit("search", results, snap, args.max_tokens, _parse_continuation(args))
    finally:
        db.close()


def _cmd_source(args) -> None:
    db, snap, _root = _open_db(args)
    try:
        continuation = None
        if args.continuation:
            try:
                continuation = json.loads(args.continuation)
            except json.JSONDecodeError:
                _fail("--continuation must be JSON")
        try:
            entries, cursor = source.query_source(
                db, snap, args.symbol, args.context, args.max_tokens, continuation
            )
        except KeyError:
            _fail(f"symbol not found: {args.symbol}")
        except ValueError as exc:
            _fail(str(exc))
        est = sum(estimate_tokens(json.dumps(e, sort_keys=True)) for e in entries)
        print(
            json.dumps(
                render_envelope(
                    "source",
                    entries,
                    snapshot_id=snap,
                    max_tokens=args.max_tokens,
                    truncated=cursor is not None,
                    continuation=cursor,
                    est_tokens=est,
                )
            )
        )
    finally:
        db.close()


def _cmd_neighbors(args) -> None:
    db, snap, _root = _open_db(args)
    try:
        _emit(
            "neighbors",
            neighbors.query_neighbors(
                db, snap, args.symbol, args.direction, args.depth, args.max_tokens
            ),
            snap,
            args.max_tokens,
            _parse_continuation(args),
        )
    finally:
        db.close()


def _cmd_report(args) -> None:
    db, snap, root = _open_db(args)
    try:
        out_dir = Path(args.out) if args.out else Path(root) / "reports"
        path = write_report(db, snap, out_dir, args.max_tokens)
        _emit(
            "report",
            [{"report": str(path), "snapshot_id": snap}],
            snap,
            args.max_tokens,
        )
    finally:
        db.close()


def _cmd_affected(args) -> None:
    db, snap, _root = _open_db(args)
    try:
        results = affected.query_affected(
            db, snap, args.base, args.head, args.max_tokens
        )
        if results is None:
            _fail(f"git diff failed for {args.base}..{args.head}")
        _emit("affected", results, snap, args.max_tokens, _parse_continuation(args))
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="audit-index")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--db", type=Path, default=None)
        p.add_argument("--max-tokens", type=int, default=2000)
        p.add_argument("--continuation", default=None)

    build = sub.add_parser("build")
    build.add_argument("--root", type=Path, required=True)
    common(build)

    overview_p = sub.add_parser("overview")
    common(overview_p)

    tree_p = sub.add_parser("tree")
    tree_p.add_argument("--path", default="")
    tree_p.add_argument("--depth", type=int, default=1)
    common(tree_p)

    search_p = sub.add_parser("search")
    search_p.add_argument("--kind", required=True)
    search_p.add_argument("--query", default=None)
    common(search_p)

    source_p = sub.add_parser("source")
    source_p.add_argument("--symbol", required=True)
    source_p.add_argument("--context", type=int, default=5)
    source_p.add_argument("--continuation", default=None)
    source_p.add_argument("--db", type=Path, default=None)
    source_p.add_argument("--max-tokens", type=int, default=2000)

    neighbors_p = sub.add_parser("neighbors")
    neighbors_p.add_argument("--symbol", required=True)
    neighbors_p.add_argument(
        "--direction", choices=["both", "in", "out"], default="both"
    )
    neighbors_p.add_argument("--depth", type=int, default=1)
    common(neighbors_p)

    report_p = sub.add_parser("report")
    report_p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output directory (default: <target-repo>/reports/)",
    )
    common(report_p)

    affected_p = sub.add_parser("affected")
    affected_p.add_argument("--base", required=True)
    affected_p.add_argument("--head", required=True)
    common(affected_p)

    args = parser.parse_args()
    dispatch = {
        "build": _cmd_build,
        "overview": _cmd_overview,
        "tree": _cmd_tree,
        "search": _cmd_search,
        "source": _cmd_source,
        "neighbors": _cmd_neighbors,
        "report": _cmd_report,
        "affected": _cmd_affected,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
