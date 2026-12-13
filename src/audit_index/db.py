import hashlib
import sqlite3
import subprocess

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from audit_index import parsers as parsers_module
from audit_index.inventory import EXCLUDED_DIRS, FileRecord, scan_tree
from audit_index.parsers import ParseResult, parse_file

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(
  id TEXT PRIMARY KEY, root TEXT NOT NULL, created_at TEXT NOT NULL,
  parser_version TEXT NOT NULL, config_hash TEXT NOT NULL,
  repo_identity TEXT NOT NULL, file_count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES snapshots(id),
  path TEXT NOT NULL, parent_path TEXT NOT NULL, lang TEXT,
  size INTEGER NOT NULL, content_hash TEXT NOT NULL, status TEXT NOT NULL,
  symlink_target TEXT, UNIQUE(snapshot_id, path));
CREATE TABLE IF NOT EXISTS symbols(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id),
  kind TEXT NOT NULL, name TEXT NOT NULL, fqn TEXT NOT NULL,
  parent_fqn TEXT, start_line INTEGER NOT NULL, end_line INTEGER NOT NULL,
  start_byte INTEGER NOT NULL, end_byte INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS indicators(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id),
  kind TEXT NOT NULL, detail TEXT NOT NULL, line INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS parse_errors(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id),
  message TEXT NOT NULL, start_byte INTEGER NOT NULL, end_byte INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS relations(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id),
  from_ref TEXT NOT NULL, to_ref TEXT NOT NULL, kind TEXT NOT NULL,
  confidence TEXT NOT NULL, location TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edges(
  id INTEGER PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES snapshots(id),
  from_ref TEXT NOT NULL, to_ref TEXT NOT NULL, kind TEXT NOT NULL,
  confidence TEXT NOT NULL, method TEXT NOT NULL, location TEXT NOT NULL);
"""

# Kinds whose targets are matched against the snapshot's declared names.
NAME_RESOLVED_KINDS = ("imports", "calls", "extends", "implements", "injects")

# Extraction technique per edge kind; confidence carries the resolution
# outcome (resolved / ambiguous / unresolved / candidate).
RELATION_METHOD = {
    "imports": "name-resolved",
    "calls": "name-resolved",
    "extends": "name-resolved",
    "implements": "name-resolved",
    "injects": "name-resolved",
    "declares_bean": "syntax",
    "uses_property": "syntax",
    "routes": "syntax",
}


@dataclass
class EdgeRecord:
    from_ref: str
    to_ref: str
    kind: str
    confidence: str = "resolved"
    method: str = "syntax"
    location: str = ""


def parse_supported(root: Path, records: list[FileRecord]) -> dict[str, ParseResult]:
    """Parse supported source files once per snapshot (read-only)."""
    parses: dict[str, ParseResult] = {}
    for r in records:
        if r.lang in ("kotlin", "java") and r.status not in ("excluded", "symlink"):
            try:
                parses[r.path] = parse_file((root / r.path).read_bytes(), r.lang)
            except OSError:
                continue
    return parses


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- snapshot identity -------------------------------------------------

    @staticmethod
    def _repo_identity(root: Path) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
        )
        url = result.stdout.strip()
        return url if url else str(root.resolve())

    @staticmethod
    def _config_hash() -> str:
        return hashlib.sha256(
            ",".join(sorted(EXCLUDED_DIRS)).encode()
        ).hexdigest()

    def _snapshot_id(self, root: Path, hashes: list[tuple[str, str]]) -> str:
        material = "\n".join(
            [
                self._repo_identity(root),
                parsers_module.PARSER_VERSION,
                self._config_hash(),
                "".join(f"{p}:{h}" for p, h in sorted(hashes)),
            ]
        )
        return hashlib.sha256(material.encode()).hexdigest()[:16]

    def latest_snapshot_id(self) -> str | None:
        row = self.conn.execute(
            "SELECT id FROM snapshots ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else None

    # -- build ---------------------------------------------------------------

    def build(
        self, root: Path, inventory: list[FileRecord], parses: dict[str, ParseResult]
    ) -> str:
        hashes = [(r.path, r.content_hash) for r in inventory]
        snap = self._snapshot_id(root, hashes)
        if self.conn.execute(
            "SELECT 1 FROM snapshots WHERE id = ?", (snap,)
        ).fetchone():
            return snap  # identical content already indexed

        self.conn.execute(
            "INSERT INTO snapshots(id, root, created_at, parser_version, "
            "config_hash, repo_identity, file_count) VALUES (?,?,?,?,?,?,?)",
            (
                snap,
                str(root.resolve()),
                datetime.now(timezone.utc).isoformat(),
                parsers_module.PARSER_VERSION,
                self._config_hash(),
                self._repo_identity(root),
                len(inventory),
            ),
        )
        file_rows: dict[str, int] = {}
        edges: list[EdgeRecord] = []
        for r in inventory:
            cur = self.conn.execute(
                "INSERT INTO files(snapshot_id, path, parent_path, lang, size, "
                "content_hash, status, symlink_target) VALUES (?,?,?,?,?,?,?,?)",
                (
                    snap,
                    r.path,
                    r.parent_path,
                    r.lang,
                    r.size,
                    r.content_hash,
                    r.status,
                    r.symlink_target,
                ),
            )
            file_id = cur.lastrowid
            file_rows[r.path] = file_id
            self._insert_parse_rows(snap, file_id, r.path, parses.get(r.path), edges)
        self._resolve_relation_edges(snap, edges)
        self._insert_edges(snap, edges)
        self.conn.commit()
        return snap

    def _insert_parse_rows(
        self,
        snap: str,
        file_id: int,
        path: str,
        parse: ParseResult | None,
        edges: list[EdgeRecord],
    ) -> None:
        file_ref = f"file:{path}"
        if path:
            parent = path.rsplit("/", 1)[0] if "/" in path else ""
            if parent:
                edges.append(
                    EdgeRecord(from_ref=f"file:{parent}", to_ref=file_ref, kind="contains")
                )
        if parse is None:
            return
        for s in parse.symbols:
            self.conn.execute(
                "INSERT INTO symbols(file_id, kind, name, fqn, parent_fqn, "
                "start_line, end_line, start_byte, end_byte) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    file_id,
                    s.kind,
                    s.name,
                    s.fqn,
                    s.parent_fqn,
                    s.start_line,
                    s.end_line,
                    s.start_byte,
                    s.end_byte,
                ),
            )
            edges.append(
                EdgeRecord(from_ref=file_ref, to_ref=f"symbol:{s.fqn}", kind="declares")
            )
            if s.parent_fqn:
                edges.append(
                    EdgeRecord(
                        from_ref=f"symbol:{s.parent_fqn}",
                        to_ref=f"symbol:{s.fqn}",
                        kind="contains",
                    )
                )
        for i in parse.indicators:
            self.conn.execute(
                "INSERT INTO indicators(file_id, kind, detail, line) VALUES (?,?,?,?)",
                (file_id, i.kind, i.detail, i.line),
            )
        for e in parse.errors:
            self.conn.execute(
                "INSERT INTO parse_errors(file_id, message, start_byte, end_byte) "
                "VALUES (?,?,?,?)",
                (file_id, e.message, e.start_byte, e.end_byte),
            )
        for rel in parse.relations:
            self.conn.execute(
                "INSERT INTO relations(file_id, from_ref, to_ref, kind, "
                "confidence, location) VALUES (?,?,?,?,?,?)",
                (
                    file_id,
                    rel.from_ref or f"file:{path}",
                    rel.to_ref,
                    rel.kind,
                    rel.confidence,
                    f"{path}:{rel.line}",
                ),
            )

    def _insert_edges(self, snap: str, edges: list[EdgeRecord]) -> None:
        for e in edges:
            self.conn.execute(
                "INSERT INTO edges(snapshot_id, from_ref, to_ref, kind, "
                "confidence, method, location) VALUES (?,?,?,?,?,?,?)",
                (snap, e.from_ref, e.to_ref, e.kind, e.confidence, e.method, e.location),
            )

    # -- incremental rebuild -------------------------------------------------

    def rebuild(self, root: Path) -> str:
        inventory = scan_tree(root)
        parses: dict[str, ParseResult] = {}

        prev = self.latest_snapshot_id()
        prev_rows: dict[str, tuple] = {}
        if prev:
            for path, content_hash in self.conn.execute(
                "SELECT path, content_hash FROM files WHERE snapshot_id = ?", (prev,)
            ):
                prev_rows[path] = (content_hash,)

        changed = []
        for r in inventory:
            old = prev_rows.get(r.path)
            if old is None or old[0] != r.content_hash:
                changed.append(r)
        parses = parse_supported(root, changed)

        snap = self._snapshot_id(root, [(r.path, r.content_hash) for r in inventory])
        if self.conn.execute(
            "SELECT 1 FROM snapshots WHERE id = ?", (snap,)
        ).fetchone():
            return snap  # nothing changed

        # Reuse stored parse rows for unchanged files, fresh for changed ones.
        self.conn.execute(
            "INSERT INTO snapshots(id, root, created_at, parser_version, "
            "config_hash, repo_identity, file_count) VALUES (?,?,?,?,?,?,?)",
            (
                snap,
                str(root.resolve()),
                datetime.now(timezone.utc).isoformat(),
                parsers_module.PARSER_VERSION,
                self._config_hash(),
                self._repo_identity(root),
                len(inventory),
            ),
        )
        edges: list[EdgeRecord] = []
        for r in inventory:
            cur = self.conn.execute(
                "INSERT INTO files(snapshot_id, path, parent_path, lang, size, "
                "content_hash, status, symlink_target) VALUES (?,?,?,?,?,?,?,?)",
                (
                    snap,
                    r.path,
                    r.parent_path,
                    r.lang,
                    r.size,
                    r.content_hash,
                    r.status,
                    r.symlink_target,
                ),
            )
            file_id = cur.lastrowid
            if r in changed:
                self._insert_parse_rows(snap, file_id, r.path, parses.get(r.path), edges)
            elif prev and r.lang in ("kotlin", "java"):
                self._copy_parse_rows(snap, prev, r.path, file_id, edges)
        self._resolve_relation_edges(snap, edges)
        self._insert_edges(snap, edges)
        self.conn.commit()
        return snap

    def _copy_parse_rows(
        self,
        snap: str,
        prev: str,
        path: str,
        new_file_id: int,
        edges: list[EdgeRecord],
    ) -> None:
        old_file = self.conn.execute(
            "SELECT id FROM files WHERE snapshot_id = ? AND path = ?", (prev, path)
        ).fetchone()
        if old_file is None:
            return
        old_id = old_file[0]
        file_ref = f"file:{path}"
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        if parent:
            edges.append(
                EdgeRecord(from_ref=f"file:{parent}", to_ref=file_ref, kind="contains")
            )
        for kind, name, fqn, parent_fqn, sl, el, sb, eb in self.conn.execute(
            "SELECT kind, name, fqn, parent_fqn, start_line, end_line, "
            "start_byte, end_byte FROM symbols WHERE file_id = ?",
            (old_id,),
        ):
            self.conn.execute(
                "INSERT INTO symbols(file_id, kind, name, fqn, parent_fqn, "
                "start_line, end_line, start_byte, end_byte) VALUES (?,?,?,?,?,?,?,?,?)",
                (new_file_id, kind, name, fqn, parent_fqn, sl, el, sb, eb),
            )
            edges.append(
                EdgeRecord(from_ref=file_ref, to_ref=f"symbol:{fqn}", kind="declares")
            )
            if parent_fqn:
                edges.append(
                    EdgeRecord(
                        from_ref=f"symbol:{parent_fqn}",
                        to_ref=f"symbol:{fqn}",
                        kind="contains",
                    )
                )
        for kind, detail, line in self.conn.execute(
            "SELECT kind, detail, line FROM indicators WHERE file_id = ?", (old_id,)
        ):
            self.conn.execute(
                "INSERT INTO indicators(file_id, kind, detail, line) VALUES (?,?,?,?)",
                (new_file_id, kind, detail, line),
            )
        for message, sb, eb in self.conn.execute(
            "SELECT message, start_byte, end_byte FROM parse_errors WHERE file_id = ?",
            (old_id,),
        ):
            self.conn.execute(
                "INSERT INTO parse_errors(file_id, message, start_byte, end_byte) "
                "VALUES (?,?,?,?)",
                (new_file_id, message, sb, eb),
            )
        for from_ref, to_ref, kind, confidence, location in self.conn.execute(
            "SELECT from_ref, to_ref, kind, confidence, location "
            "FROM relations WHERE file_id = ?",
            (old_id,),
        ):
            self.conn.execute(
                "INSERT INTO relations(file_id, from_ref, to_ref, kind, "
                "confidence, location) VALUES (?,?,?,?,?,?)",
                (new_file_id, from_ref, to_ref, kind, confidence, location),
            )

    def _resolve_relation_edges(self, snap: str, edges: list[EdgeRecord]) -> None:
        """Resolve candidate relations against the snapshot's declared names.

        Name resolution, never type resolution: a target that matches one
        declared fqn by name is `resolved`; several matches are
        `ambiguous`; none is `unresolved`. Bean injections that cannot be
        matched to a bean declared in this snapshot stay `candidate`.
        """
        fqns = {
            row[0]
            for row in self.conn.execute(
                "SELECT s.fqn FROM symbols s JOIN files f ON f.id = s.file_id "
                "WHERE f.snapshot_id = ?",
                (snap,),
            )
        }
        name_map: dict[str, list[str]] = {}
        for fqn in fqns:
            name_map.setdefault(fqn.rsplit(".", 1)[-1], []).append(fqn)
        beans: set[str] = set()
        for (to_ref,) in self.conn.execute(
            "SELECT r.to_ref FROM relations r JOIN files f ON f.id = r.file_id "
            "WHERE f.snapshot_id = ? AND r.kind = 'declares_bean'",
            (snap,),
        ):
            if to_ref.startswith("bean:"):
                beans.add(to_ref[len("bean:") :])

        for from_ref, to_ref, kind, confidence, location in self.conn.execute(
            "SELECT r.from_ref, r.to_ref, r.kind, r.confidence, r.location "
            "FROM relations r JOIN files f ON f.id = r.file_id "
            "WHERE f.snapshot_id = ?",
            (snap,),
        ):
            method = RELATION_METHOD.get(kind, "name-resolved")
            if kind in ("imports", "calls", "extends", "implements"):
                target = to_ref[len("symbol:") :]
                if target in fqns:
                    confidence = "resolved"
                else:
                    matches = name_map.get(target.rsplit(".", 1)[-1], [])
                    if len(matches) == 1:
                        to_ref = f"symbol:{matches[0]}"
                        confidence = "resolved"
                    elif len(matches) > 1:
                        confidence = "ambiguous"
                    else:
                        confidence = "unresolved"
            elif kind == "injects":
                confidence = (
                    "resolved" if to_ref[len("bean:") :] in beans else "candidate"
                )
            # declares_bean / uses_property / routes keep parse confidence
            edges.append(
                EdgeRecord(
                    from_ref=from_ref,
                    to_ref=to_ref,
                    kind=kind,
                    confidence=confidence,
                    method=method,
                    location=location,
                )
            )

    def store_edges(self, snapshot_id: str, edges: list[EdgeRecord]) -> None:
        self._insert_edges(snapshot_id, edges)
        self.conn.commit()
