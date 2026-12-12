"""Generate Aider's repository map for a fixture snapshot, headless.

Runs under Aider's own Python environment (its bundled tree-sitter
language pack resolves there). No LLM calls: the map is graph-ranked
tree-sitter output and the ranking does not consult a model — the model
object is a chars/4 stub for Aider's token estimation only.

Aider writes a tags cache beside the repo root, so the fixture is copied
to a temp dir first; the temp dir is removed after the map is written.

Usage: prepare_repomap.py FIXTURE_DIR OUT_PATH
Run with: ~/.local/share/uv/tools/aider-chat/bin/python
"""

import shutil
import subprocess
import sys
import tempfile

from pathlib import Path

SOURCE_SUFFIXES = {
    ".kt", ".kts", ".java", ".xml", ".yml", ".yaml", ".json",
    ".sql", ".sh", ".properties", ".gradle", ".md",
}


class _DummyModel:
    """RepoMap uses the model only for token_count; chars/4 keeps the map
    generation fully offline."""

    def token_count(self, text):
        return max(1, len(text) // 4)


class _DummyIO:
    """RepoMap's io surface (read_text + tool_*); no terminal, no LLM."""

    def read_text(self, path):
        return Path(path).read_text(encoding="utf-8", errors="replace")

    def tool_error(self, *args, **kwargs):
        pass

    def tool_output(self, *args, **kwargs):
        pass

    def tool_warning(self, *args, **kwargs):
        pass


def _list_source_files(root: Path) -> list[Path]:
    if (root / ".git").exists():
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files"],
            capture_output=True,
            text=True,
        )
        paths = [root / line for line in result.stdout.splitlines() if line]
    else:
        paths = [p for p in root.rglob("*") if p.is_file()]
    return sorted(
        p for p in paths if p.suffix in SOURCE_SUFFIXES and p.is_file()
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: prepare_repomap.py FIXTURE_DIR OUT_PATH", file=sys.stderr)
        return 2
    fixture = Path(argv[1])
    out = Path(argv[2])

    from aider import __version__ as aider_version
    from aider.repomap import RepoMap

    tmp = Path(tempfile.mkdtemp(prefix="repomap-"))
    try:
        staged = tmp / "repo"
        shutil.copytree(fixture, staged)
        files = _list_source_files(staged)
        rm = RepoMap(
            map_tokens=1024, root=str(staged), main_model=_DummyModel(), io=_DummyIO()
        )
        repo_map = rm.get_repo_map([], files)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if not repo_map:
        print("RepoMap produced no output", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# Aider repository map — version {aider_version}, "
        "method: RepoMap.get_repo_map via python API (offline, no LLM)\n"
    )
    out.write_text(header + repo_map)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
