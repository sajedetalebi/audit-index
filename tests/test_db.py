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


REL_KINDS = (
    "imports",
    "calls",
    "extends",
    "implements",
    "declares_bean",
    "injects",
    "uses_property",
    "routes",
)


def _make_rel_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "b.kt").write_text(
        "package p\n\nclass Repo {\n    fun find(id: Long): Long = id\n}\n"
    )
    (root / "a.kt").write_text(
        "package q\n\nimport p.Repo\n\n"
        "class Ctl(private val repo: Repo) {\n"
        "    fun m(id: Long): Long = repo.find(id)\n"
        "    fun n(id: Long): Int = missing(id)\n"
        "}\n"
    )
    return root


def _rel_edges(db: Database, snapshot_id: str) -> list[tuple]:
    return db.conn.execute(
        "SELECT from_ref, to_ref, kind, confidence, method, location "
        "FROM edges WHERE snapshot_id = ? AND kind IN (%s) "
        "ORDER BY kind, from_ref, to_ref"
        % ",".join("?" * len(REL_KINDS)),
        (snapshot_id, *REL_KINDS),
    ).fetchall()


def test_relations_resolved_and_unresolved(tmp_path):
    db = Database(tmp_path / "t.db")
    snap = db.rebuild(_make_rel_repo(tmp_path))
    edges = _rel_edges(db, snap)
    assert (
        "file:a.kt",
        "symbol:p.Repo",
        "imports",
        "resolved",
        "name-resolved",
        "a.kt:3",
    ) in edges
    assert (
        "symbol:q.Ctl.m",
        "symbol:p.Repo.find",
        "calls",
        "resolved",
        "name-resolved",
        "a.kt:6",
    ) in edges
    assert (
        "symbol:q.Ctl.n",
        "symbol:missing",
        "calls",
        "unresolved",
        "name-resolved",
        "a.kt:7",
    ) in edges


def test_relations_ambiguous_name(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_rel_repo(tmp_path)
    (root / "c.kt").write_text(
        "package r\n\nclass Other {\n    fun find(id: Long): Long = id\n}\n"
    )
    (root / "a.kt").write_text(
        "package q\n\nclass Ctl {\n"
        "    fun m(id: Long): Long = find(id)\n"
        "}\n"
    )
    snap = db.rebuild(root)
    edges = _rel_edges(db, snap)
    assert ("symbol:q.Ctl.m", "symbol:find", "calls", "ambiguous", "name-resolved", "a.kt:4") in edges


def test_relations_copied_for_unchanged_file(tmp_path):
    db = Database(tmp_path / "t.db")
    root = _make_rel_repo(tmp_path)
    snap1 = db.rebuild(root)
    before = _rel_edges(db, snap1)
    (root / "sub" / "b.kt").write_text(
        "package p\n\nclass Repo {\n    fun find(id: Long): Long = id\n    fun extra(): Unit {}\n}\n"
    )
    snap2 = db.rebuild(root)
    assert snap2 != snap1
    after = _rel_edges(db, snap2)
    a_before = [e for e in before if "a.kt" in (e[0], e[5])]
    a_after = [e for e in after if "a.kt" in (e[0], e[5])]
    assert a_before == a_after


def test_spring_edges_stored_with_confidence(tmp_path):
    db = Database(tmp_path / "t.db")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "s.kt").write_text(
        'package p\n\n'
        "@RestController\n"
        "class Ctl(private val repo: Repo) {\n"
        '    @GetMapping("/api/x")\n'
        '    fun m(): String = "x"\n'
        "}\n\n"
        "@Service\n"
        "class Repo\n"
    )
    snap = db.rebuild(root)
    edges = _rel_edges(db, snap)
    assert ("symbol:p.Ctl", "bean:ctl", "declares_bean", "resolved", "syntax", "s.kt:3") in edges
    assert ("symbol:p.Repo", "bean:repo", "declares_bean", "resolved", "syntax", "s.kt:9") in edges
    assert ("symbol:p.Ctl", "bean:repo", "injects", "resolved", "name-resolved", "s.kt:3") in edges
    assert ("symbol:p.Ctl.m", "route:GET /api/x", "routes", "resolved", "syntax", "s.kt:5") in edges
