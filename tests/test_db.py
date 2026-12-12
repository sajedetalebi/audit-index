import sqlite3

from pathlib import Path

import pytest

from audit_index import parsers as parsers_module
from audit_index.db import Database


def _make_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a.kt").write_text(
        "package p\n\nclass A {\n    fun m(): Int = 1\n}\n"
    )
    (root / "b.java").write_text(
        "package p;\n\npublic class B {\n    public void n() {}\n}\n"
    )
    return root


def _symbol_rows(db: Database, snapshot_id: str) -> dict[str, list[tuple]]:
    rows = db.conn.execute(
        "SELECT f.path, s.kind, s.name, s.fqn, s.start_line, s.end_line "
        "FROM symbols s JOIN files f ON f.id = s.file_id "
        "WHERE f.snapshot_id = ? ORDER BY f.path, s.fqn",
        (snapshot_id,),
    ).fetchall()
    by_path: dict[str, list[tuple]] = {}
    for path, kind, name, fqn, start, end in rows:
        by_path.setdefault(path, []).append((kind, name, fqn, start, end))
    return by_path


def test_rebuild_twice_same_snapshot_id(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    id1 = db.rebuild(root)
    id2 = db.rebuild(root)
    assert id1 == id2
    assert len(id1) == 16


def test_changed_file_reparsed_only(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    id1 = db.rebuild(root)
    before = _symbol_rows(db, id1)
    (root / "sub" / "a.kt").write_text(
        "package p\n\nclass A {\n    fun m(): Int = 2\n    fun z(): Int = 3\n}\n"
    )
    id2 = db.rebuild(root)
    after = _symbol_rows(db, id2)
    assert after["sub/a.kt"] != before["sub/a.kt"]
    assert after["b.java"] == before["b.java"]


def test_removed_file_gone(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    db.rebuild(root)
    (root / "b.java").unlink()
    id2 = db.rebuild(root)
    rows = db.conn.execute(
        "SELECT path FROM files WHERE snapshot_id = ? AND path = 'b.java'",
        (id2,),
    ).fetchall()
    assert rows == []


def test_parser_version_bump_new_snapshot(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    id1 = db.rebuild(root)
    original = parsers_module.PARSER_VERSION
    parsers_module.PARSER_VERSION = "0.9.9-test"
    try:
        id2 = db.rebuild(root)
    finally:
        parsers_module.PARSER_VERSION = original
    assert id2 != id1


def test_edges_contains_and_declares(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    snap = db.rebuild(root)
    declares = db.conn.execute(
        "SELECT COUNT(*) FROM edges WHERE snapshot_id = ? "
        "AND kind = 'declares' AND from_ref = 'file:sub/a.kt'",
        (snap,),
    ).fetchone()[0]
    assert declares == 2  # class A and method A.m
    dir_contains = db.conn.execute(
        "SELECT COUNT(*) FROM edges WHERE snapshot_id = ? "
        "AND kind = 'contains' AND from_ref = 'file:sub' "
        "AND to_ref = 'file:sub/a.kt'",
        (snap,),
    ).fetchone()[0]
    assert dir_contains == 1
    symbol_contains = db.conn.execute(
        "SELECT COUNT(*) FROM edges WHERE snapshot_id = ? "
        "AND kind = 'contains' AND from_ref = 'symbol:p.A' "
        "AND to_ref = 'symbol:p.A.m'",
        (snap,),
    ).fetchone()[0]
    assert symbol_contains == 1


def test_unique_constraint_holds(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    snap = db.rebuild(root)
    with pytest.raises(sqlite3.IntegrityError):
        db.conn.execute(
            "INSERT INTO files(snapshot_id, path, parent_path, lang, size, "
            "content_hash, status) VALUES (?, 'sub/a.kt', 'sub', 'kotlin', "
            "1, 'h', 'tracked')",
            (snap,),
        )


def test_latest_snapshot_id(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_repo(tmp_path)
    snap = db.rebuild(root)
    assert db.latest_snapshot_id() == snap


def test_edges_for_unparsed_files(tmp_path):
    db = Database(tmp_path / "t.db")
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "config.yml").write_text("server:\n  port: 8080\n")
    snap = db.rebuild(root)
    contains = db.conn.execute(
        "SELECT COUNT(*) FROM edges WHERE snapshot_id = ? "
        "AND kind = 'contains' AND from_ref = 'file:sub' "
        "AND to_ref = 'file:sub/config.yml'",
        (snap,),
    ).fetchone()[0]
    assert contains == 1
    declares = db.conn.execute(
        "SELECT COUNT(*) FROM edges WHERE snapshot_id = ? "
        "AND kind = 'declares' AND from_ref = 'file:sub/config.yml'",
        (snap,),
    ).fetchone()[0]
    assert declares == 0
