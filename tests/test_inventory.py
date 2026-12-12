import subprocess

from pathlib import Path

from audit_index.inventory import language_for_path, resolve_within, scan_tree


def _git_init(root: Path) -> None:
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "t@t.ir"], check=True
    )
    subprocess.run(
        ["git", "-C", str(root), "config", "user.name", "T T"], check=True
    )


def _statuses(records):
    return {r.path: r.status for r in records}


def test_tracked_untracked_ignored(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _git_init(root)
    (root / "tracked.txt").write_text("t")
    (root / "untracked.txt").write_text("u")
    (root / ".gitignore").write_text("ignored.txt\n")
    (root / "ignored.txt").write_text("i")
    subprocess.run(["git", "-C", str(root), "add", "tracked.txt"], check=True)
    st = _statuses(scan_tree(root))
    assert st["tracked.txt"] == "tracked"
    assert st["untracked.txt"] == "untracked"
    assert st["ignored.txt"] == "ignored"


def test_ignored_sensitive_files_recorded(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _git_init(root)
    (root / "k8s").mkdir()
    (root / "k8s" / "deploy.yml").write_text("apiVersion: v1\n")
    (root / ".gitignore").write_text("k8s/\n")
    st = _statuses(scan_tree(root))
    assert st["k8s/deploy.yml"] == "ignored"


def test_symlink_outside_recorded_not_followed(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    (root / "link.kt").symlink_to(outside)
    recs = scan_tree(root)
    link = next(r for r in recs if r.path == "link.kt")
    assert link.status == "symlink"
    assert link.symlink_target is not None


def test_symlink_cycle_recorded_not_followed(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a").symlink_to(root / "b")
    (root / "b").symlink_to(root / "a")
    paths = {r.path for r in scan_tree(root)}
    assert "a" in paths and "b" in paths


def test_binary_file_hashed(tmp_path):
    root = tmp_path / "plain"
    root.mkdir()
    (root / "blob.bin").write_bytes(b"\xff\xfe\x00\x01garbage")
    recs = scan_tree(root)
    blob = next(r for r in recs if r.path == "blob.bin")
    assert len(blob.content_hash) == 64
    assert blob.status == "untracked"


def test_non_git_fallback_walk(tmp_path):
    root = tmp_path / "plain"
    root.mkdir()
    (root / "a.kt").write_text("x")
    (root / "sub").mkdir()
    (root / "sub" / "b.java").write_text("y")
    st = _statuses(scan_tree(root))
    assert st["a.kt"] == "untracked"
    assert st["sub/b.java"] == "untracked"


def test_resolve_within_rejects_traversal(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "sub").mkdir()
    (root / "sub" / "file.txt").write_text("x")
    outside = tmp_path / "outside.txt"
    outside.write_text("o")
    (root / "esc").symlink_to(outside)
    assert resolve_within(root, "../x") is None
    assert resolve_within(root, "/etc/passwd") is None
    assert resolve_within(root, "esc") is None
    assert resolve_within(root, "sub/file.txt") == (
        root / "sub" / "file.txt"
    ).resolve()
    assert resolve_within(root, "missing.txt") == (root / "missing.txt").resolve()


def test_language_for_path():
    assert language_for_path("a/b/X.kt") == "kotlin"
    assert language_for_path("Dockerfile") == "dockerfile"
    assert language_for_path("src/App.java") == "java"
    assert language_for_path("x.unknown") is None
