import hashlib
import os
import subprocess

from dataclasses import dataclass
from pathlib import Path

EXCLUDED_DIRS = {".git", ".venv", "target", "build", "node_modules"}

LANGUAGE_MAP = {
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".java": "java",
    ".xml": "xml",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".properties": "properties",
    ".sql": "sql",
    ".sh": "shell",
    ".gradle": "gradle",
    ".md": "markdown",
}


def language_for_path(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    if name.lower().startswith("dockerfile"):
        return "dockerfile"
    suffix = name[name.rfind(".") :].lower() if "." in name else ""
    return LANGUAGE_MAP.get(suffix)


@dataclass
class FileRecord:
    path: str
    parent_path: str
    lang: str | None
    size: int
    content_hash: str
    status: str
    symlink_target: str | None = None


def list_git_files(root: Path) -> tuple[set[str], set[str], set[str]]:
    """(tracked, untracked_relevant, ignored) via read-only git subprocesses."""

    def run(*args: str) -> list[str]:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
        )
        return [line for line in result.stdout.splitlines() if line]

    tracked = set(run("ls-files", "--cached"))
    untracked = set(run("ls-files", "--others", "--exclude-standard"))
    ignored = set(run("ls-files", "--others", "-i", "--exclude-standard"))
    return tracked, untracked, ignored


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record(
    root: Path,
    rel: Path,
    *,
    status: str,
    lang: str | None,
    size: int,
    content_hash: str,
    symlink_target: str | None = None,
) -> FileRecord:
    return FileRecord(
        path=rel.as_posix() if str(rel) != "." else "",
        parent_path=rel.parent.as_posix() if str(rel.parent) != "." else "",
        lang=lang,
        size=size,
        content_hash=content_hash,
        status=status,
        symlink_target=symlink_target,
    )


def scan_tree(root: Path) -> list[FileRecord]:
    """Deterministic inventory. Symlinks are recorded, never followed.

    Ignored and excluded files stay in the inventory with their status —
    never silently omitted. Excluded dirs are recorded as one entry and
    not descended. Raises ValueError for a missing or non-directory root
    (a silent empty inventory would hide the whole repository).
    """
    if not root.is_dir():
        raise ValueError(f"root is not a directory: {root}")
    root = root.resolve()
    is_git = (root / ".git").exists()
    tracked, untracked, ignored = (
        list_git_files(root) if is_git else (set(), set(), set())
    )
    records: list[FileRecord] = []

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirpath_p = Path(dirpath)
        rel_dir = dirpath_p.relative_to(root)
        kept_dirs = []
        for d in sorted(dirnames):
            dpath = dirpath_p / d
            rel = rel_dir / d
            if d in EXCLUDED_DIRS:
                records.append(
                    _record(root, rel, status="excluded", lang=None, size=0, content_hash=_sha256_bytes(b""))
                )
            elif dpath.is_symlink():
                records.append(
                    _record(
                        root,
                        rel,
                        status="symlink",
                        lang=None,
                        size=0,
                        content_hash=_sha256_bytes(str(dpath.readlink()).encode()),
                        symlink_target=str(dpath.readlink()),
                    )
                )
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for f in sorted(filenames):
            fpath = dirpath_p / f
            rel = rel_dir / f
            posix = rel.as_posix()
            if fpath.is_symlink():
                target = str(fpath.readlink())
                records.append(
                    _record(
                        root,
                        rel,
                        status="symlink",
                        lang=language_for_path(posix),
                        size=0,
                        content_hash=_sha256_bytes(target.encode()),
                        symlink_target=target,
                    )
                )
                continue
            try:
                data = fpath.read_bytes()
            except OSError:
                data = b""
            status = (
                "tracked" if posix in tracked else
                "ignored" if posix in ignored else
                "untracked"
            )
            records.append(
                _record(
                    root,
                    rel,
                    status=status,
                    lang=language_for_path(posix),
                    size=len(data),
                    content_hash=_sha256_bytes(data),
                )
            )

    return records


def resolve_within(root: Path, rel: str) -> Path | None:
    """Resolve rel under root; reject absolute paths, `..`, and symlink
    escapes. Returns None when the resolved path leaves root."""
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        return None
    root_resolved = root.resolve()
    candidate = (root_resolved / p).resolve()
    if candidate == root_resolved or root_resolved in candidate.parents:
        return candidate
    return None
