import shutil
import subprocess
import time

from dataclasses import dataclass, field
from pathlib import Path

from benchmarks.harness.config import VariantSpec
from benchmarks.harness.prompts import assemble_prompt
from benchmarks.harness.sessions import discover_new_sessions, snapshot_sessions


@dataclass
class RunOutcome:
    failed: bool
    exit_code: int
    duration_sec: float
    output_dir: Path
    transcript_paths: list[Path] = field(default_factory=list)
    stdout_tail: str = ""
    indexing_time_sec: float | None = None


def stage_fixture(fixture_dir: Path, scratch_dir: Path) -> Path:
    """Copy the fixture without LABELS.md, git-pinned for verifier refs."""
    staged = scratch_dir / "fixture"
    shutil.copytree(fixture_dir, staged, ignore=shutil.ignore_patterns("LABELS.md"))
    subprocess.run(["git", "-C", str(staged), "init", "-q"], check=True)
    subprocess.run(
        ["git", "-C", str(staged), "config", "user.email", "bench@local"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(staged), "config", "user.name", "Bench"], check=True
    )
    subprocess.run(["git", "-C", str(staged), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(staged), "commit", "-qm", "fixture snapshot"],
        check=True,
    )
    return staged


def _project_slug(path: Path) -> str:
    """Claude Code's project-dir naming: absolute path with / -> -."""
    return "-" + str(path.resolve()).lstrip("/").replace("/", "-")


def run_one(
    spec: VariantSpec,
    fixture_dir: Path,
    scratch_dir: Path,
    claude_cmd: str,
    timeout_sec: int,
    projects_dir: Path | None = None,
    permission_mode: str = "default",
    session_prefix: str | None = None,
) -> RunOutcome:
    """One headless benchmark run. Never executes repository code except
    the audit-index build for variant D (which is our own tooling).

    permission_mode is per-run policy: live runs pass "bypassPermissions"
    only with explicit user sign-off at the pilot/matrix gates (design
    §7); tests and dry runs keep the default.

    session_prefix scopes transcript discovery to the run's own project
    dir (default: the staged fixture's project slug) so concurrent
    sessions elsewhere are never attributed to this run.
    """
    projects = projects_dir or (Path.home() / ".claude" / "projects")
    staged = stage_fixture(fixture_dir, scratch_dir)
    output_dir = scratch_dir / "output"
    prefix = session_prefix or _project_slug(staged)

    db_path = None
    indexing_time: float | None = None
    if spec.db_path is not None or "adapter" in spec.extra_parts:
        db_path = spec.db_path or (scratch_dir / "index.db")
        t0 = time.monotonic()
        subprocess.run(
            ["audit-index", "build", "--root", str(staged), "--db", str(db_path)],
            check=True,
            capture_output=True,
        )
        indexing_time = time.monotonic() - t0

    prompt = assemble_prompt(spec, staged, output_dir, db_path=db_path)
    before = snapshot_sessions(projects)
    start = time.monotonic()
    try:
        cmd = [
            claude_cmd,
            "-p",
            prompt,
            "--permission-mode",
            permission_mode,
        ]
        if spec.model:
            cmd += ["--model", spec.model]
        proc = subprocess.run(
            cmd,
            cwd=staged,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        exit_code = proc.returncode
        stdout_tail = proc.stdout[-500:]
    except subprocess.TimeoutExpired:
        exit_code = -1
        stdout_tail = "TIMEOUT"
    duration = time.monotonic() - start
    transcripts = [
        p
        for p in discover_new_sessions(before, projects)
        if prefix in str(p)
    ]
    return RunOutcome(
        failed=(exit_code != 0),
        exit_code=exit_code,
        duration_sec=duration,
        output_dir=output_dir,
        transcript_paths=transcripts,
        stdout_tail=stdout_tail,
        indexing_time_sec=indexing_time,
    )
