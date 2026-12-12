import json
import subprocess
import sys

from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"
PROJECT = FIXTURE.parents[1]


def run_cli(tmp_path, *args, db):
    full = [sys.executable, "-m", "audit_index.cli", *args, "--db", str(db)]
    result = subprocess.run(
        full, capture_output=True, text=True, cwd=PROJECT
    )
    try:
        out = json.loads(result.stdout)
    except json.JSONDecodeError:
        out = None
    return result, out


def build(db):
    result, _ = run_cli(None, "build", "--root", str(FIXTURE), db=db)
    assert result.returncode == 0, result.stderr


def test_report_writes_markdown(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    out_dir = tmp_path / "report"
    result, out = run_cli(tmp_path, "report", "--out", str(out_dir), db=db)
    assert result.returncode == 0, result.stderr
    report = out_dir / "REPORT.md"
    assert report.is_file()
    text = report.read_text()
    assert "# audit-index report" in text
    assert "## Issues" in text
    assert "## Analysis" in text
    assert "## Parse errors" in text
    assert "OrderController" in text
    # honesty note is part of every report
    assert "syntactic" in text.lower()
    assert out["results"][0]["report"].endswith("REPORT.md")


def test_report_issues_prioritized(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, _ = run_cli(tmp_path, "report", "--out", str(tmp_path), db=db)
    assert result.returncode == 0
    text = (tmp_path / "REPORT.md").read_text()
    # the fixture: hardcoded secret (critical) + sinks + unguarded
    # controllers (high) — criticals must come before highs
    assert "| critical |" in text
    assert "| high |" in text
    assert text.index("| critical |") < text.index("| high |")
    assert "Hardcoded secret match" in text
    assert "without visible authorization" in text
    # issues are numbered
    assert "I-01" in text
    # every issue demands source verification
    assert text.count("Verify in source") >= 3


def test_report_without_snapshot_fails(tmp_path):
    db = tmp_path / "empty.db"
    result, out = run_cli(tmp_path, "report", "--out", str(tmp_path), db=db)
    assert result.returncode != 0
    assert "error" in out


def test_report_defaults_to_target_reports_dir(tmp_path):
    import shutil

    staged = tmp_path / "staged"
    shutil.copytree(FIXTURE, staged)
    db = tmp_path / "i.db"
    result, _ = run_cli(None, "build", "--root", str(staged), db=db)
    assert result.returncode == 0
    result, out = run_cli(tmp_path, "report", db=db)
    assert result.returncode == 0, result.stderr
    assert (staged / "reports" / "REPORT.md").is_file()
    assert out["results"][0]["report"].endswith("reports/REPORT.md")
