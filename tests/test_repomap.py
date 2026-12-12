import subprocess

from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"
SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "benchmarks"
    / "prepare_repomap.py"
)
AIDER_PY = (
    Path.home()
    / ".local"
    / "share"
    / "uv"
    / "tools"
    / "aider-chat"
    / "bin"
    / "python"
)


def test_repomap_contains_symbols(tmp_path):
    assert AIDER_PY.exists(), "aider not installed (uv tool install aider-chat)"
    out = tmp_path / "repomap.txt"
    result = subprocess.run(
        [str(AIDER_PY), str(SCRIPT), str(FIXTURE), str(out)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr
    text = out.read_text()
    assert len(text) > 100
    assert "OrderController" in text
    assert "WebhookController" in text
    assert "Aider repository map" in text
