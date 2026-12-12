import os

from pathlib import Path


def snapshot_sessions(projects_dir: Path) -> dict[str, int]:
    """path -> mtime for every session transcript currently on disk."""
    if not projects_dir.is_dir():
        return {}
    return {
        str(p): int(p.stat().st_mtime)
        for p in projects_dir.rglob("*.jsonl")
    }


def discover_new_sessions(before: dict[str, int], projects_dir: Path) -> list[Path]:
    """Transcripts that appeared after the `before` snapshot."""
    after = snapshot_sessions(projects_dir)
    return sorted(Path(p) for p in after if p not in before)
