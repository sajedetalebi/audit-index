import shutil
import subprocess

from pathlib import Path


def test_cli_on_path_outside_repo(tmp_path):
    # User-level install only: the repo venv must not satisfy this test.
    clean_path = (
        "/usr/bin:/bin:/usr/sbin:/sbin:"
        + str(Path.home() / ".local" / "bin")
    )
    exe = shutil.which("audit-index", path=clean_path)
    assert exe is not None, (
        "audit-index not installed at user level; run 'uv tool install .'"
    )
    result = subprocess.run(
        [exe, "--help"], capture_output=True, text=True, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
    assert "build" in result.stdout
