import json
import os
import subprocess
import time

from pathlib import Path

from benchmarks.harness.config import VARIANT_SPECS
from benchmarks.harness.findings import extract_findings
from benchmarks.harness.prompts import assemble_prompt
from benchmarks.harness.runner import run_one, stage_fixture
from benchmarks.harness.sessions import discover_new_sessions, snapshot_sessions

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"
FAKE = (
    Path(__file__).resolve().parents[1]
    / "benchmarks"
    / "fake_claude"
    / "fake_claude.sh"
)
ADAPTER = (
    Path(__file__).resolve().parents[1] / "adapter" / "adapter-block.md"
).read_text()


def _run_fake(tmp_path, projects_dir, out_dir, **env_overrides):
    env = {
        "FAKE_PROJECTS": str(projects_dir),
        "FAKE_OUT": str(out_dir),
        "FAKE_SKILL": env_overrides.pop("FAKE_SKILL", "cloudflare"),
        "FAKE_EXIT": env_overrides.pop("FAKE_EXIT", "0"),
    }
    env.update(env_overrides)
    return subprocess.run(
        [str(FAKE)], capture_output=True, text=True, env={**os.environ, **env}
    )


def test_prompt_isolation_A_has_no_adapter_text(tmp_path):
    staged = stage_fixture(FIXTURE, tmp_path)
    out = tmp_path / "out"
    prompt_a = assemble_prompt(VARIANT_SPECS["A"], staged, out)
    assert "audit-index" not in prompt_a
    assert "IDOR" not in prompt_a
    assert "mass assignment" not in prompt_a.lower()
    assert "REPOMAP-CONTENT-42" not in prompt_a

    prompt_c = assemble_prompt(
        VARIANT_SPECS["C"], staged, out, repomap_text="REPOMAP-CONTENT-42"
    )
    assert "REPOMAP-CONTENT-42" in prompt_c

    prompt_d = assemble_prompt(
        VARIANT_SPECS["D"], staged, out, db_path=tmp_path / "index.db"
    )
    assert "Start repository exploration with audit-index overview" in prompt_d
    assert str(tmp_path / "index.db") in prompt_d

    prompt_bh = assemble_prompt(VARIANT_SPECS["BH"], staged, out)
    assert "no live targets" in prompt_bh.lower()
    assert "audit-index" not in prompt_bh


def test_extract_findings_cloudflare_and_bughunter(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    out = tmp_path / "out"
    _run_fake(tmp_path, projects, out, FAKE_SKILL="cloudflare")
    findings = extract_findings(out, "cloudflare")
    assert findings is not None
    assert findings[0]["fingerprint"] == "fp1"
    assert "OrderController.kt" in findings[0]["files"][0]

    out_bh = tmp_path / "out-bh"
    _run_fake(tmp_path, projects, out_bh, FAKE_SKILL="bughunter")
    bh = extract_findings(out_bh, "bughunter")
    assert bh is not None
    assert {f["fingerprint"] for f in bh} == {"BH-1", "BH-2"}
    assert any("TokenService.kt" in f for f in bh[1]["files"])
    assert any("OrderController.kt" in f for f in bh[0]["files"])

    assert extract_findings(tmp_path / "missing", "cloudflare") is None


def test_run_one_records_outcome(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    scratch = tmp_path / "scratch"
    os.environ["FAKE_PROJECTS"] = str(projects)
    os.environ["FAKE_OUT"] = str(scratch / "output")
    try:
        outcome = run_one(
            VARIANT_SPECS["A"],
            FIXTURE,
            scratch,
            str(FAKE),
            timeout_sec=30,
            projects_dir=projects,
            session_prefix="fake-",
        )
    finally:
        del os.environ["FAKE_PROJECTS"]
        del os.environ["FAKE_OUT"]
    assert outcome.failed is False
    assert outcome.exit_code == 0
    assert outcome.duration_sec > 0
    assert len(outcome.transcript_paths) == 1
    assert outcome.output_dir.is_dir()


def test_run_one_ignores_foreign_sessions(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    scratch = tmp_path / "scratch"
    os.environ["FAKE_PROJECTS"] = str(projects)
    os.environ["FAKE_OUT"] = str(scratch / "output")
    # a concurrent session elsewhere must not be attributed to the run
    foreign = projects / "other-project"
    foreign.mkdir()
    (foreign / "other.jsonl").write_text("{}\n")
    try:
        outcome = run_one(
            VARIANT_SPECS["A"],
            FIXTURE,
            scratch,
            str(FAKE),
            timeout_sec=30,
            projects_dir=projects,
            session_prefix="fake-",
        )
    finally:
        del os.environ["FAKE_PROJECTS"]
        del os.environ["FAKE_OUT"]
    names = [p.name for p in outcome.transcript_paths]
    assert names != ["other.jsonl"]
    assert len(outcome.transcript_paths) == 1
    assert "other.jsonl" not in names


def test_run_one_D_builds_index(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    scratch = tmp_path / "scratch"
    os.environ["FAKE_PROJECTS"] = str(projects)
    os.environ["FAKE_OUT"] = str(scratch / "output")
    try:
        outcome = run_one(
            VARIANT_SPECS["D"],
            FIXTURE,
            scratch,
            str(FAKE),
            timeout_sec=30,
            projects_dir=projects,
            session_prefix="fake-",
        )
    finally:
        del os.environ["FAKE_PROJECTS"]
        del os.environ["FAKE_OUT"]
    assert outcome.indexing_time_sec is not None
    assert outcome.indexing_time_sec > 0
    assert (scratch / "index.db").exists()


def test_failed_run_recorded_as_failed(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    os.environ["FAKE_EXIT"] = "1"
    os.environ["FAKE_PROJECTS"] = str(projects)
    os.environ["FAKE_OUT"] = str(tmp_path / "scratch" / "output")
    try:
        outcome = run_one(
            VARIANT_SPECS["A"],
            FIXTURE,
            tmp_path / "scratch",
            str(FAKE),
            timeout_sec=30,
            projects_dir=projects,
            session_prefix="fake-",
        )
    finally:
        del os.environ["FAKE_EXIT"]
        del os.environ["FAKE_PROJECTS"]
        del os.environ["FAKE_OUT"]
    assert outcome.failed is True
    assert outcome.exit_code == 1


def test_discover_new_sessions_ignores_pre_existing(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    pre = projects / "old"
    pre.mkdir()
    (pre / "old.jsonl").write_text("{}\n")
    before = snapshot_sessions(projects)
    _run_fake(tmp_path, projects, tmp_path / "out")
    new = discover_new_sessions(before, projects)
    assert [p.name for p in new] != ["old.jsonl"]
    assert len(new) == 1
    assert "old.jsonl" not in [p.name for p in new]


def test_stage_fixture_has_no_labels(tmp_path):
    staged = stage_fixture(FIXTURE, tmp_path)
    assert not (staged / "LABELS.md").exists()
    for p in staged.rglob("*"):
        if p.is_file():
            assert "VULN-1" not in p.read_text(
                errors="replace"
            ), f"label leaked into {p}"
