import json
import shutil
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


def build(db, root=FIXTURE):
    result, out = run_cli(None, "build", "--root", str(root), db=db)
    assert result.returncode == 0, result.stderr
    return out


def test_build_and_overview(tmp_path):
    db = tmp_path / "i.db"
    out = build(db)
    assert out["query"] == "build"
    assert out["meta"]["truncated"] is False
    result, out = run_cli(tmp_path, "overview", db=db)
    assert result.returncode == 0, result.stderr
    assert out["meta"]["est_tokens"] <= 2000
    entrypoints = next(
        x["entrypoints"] for x in out["results"] if "entrypoints" in x
    )
    fqns = [e["fqn"] for e in entrypoints]
    assert any("OrderController" in f for f in fqns)
    assert any("WebhookController" in f for f in fqns)
    languages = next(x["languages"] for x in out["results"] if "languages" in x)
    assert languages["kotlin"] >= 12


def test_overview_bounded_sections(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(tmp_path, "overview", "--max-tokens", "300", db=db)
    assert result.returncode == 0, result.stderr
    assert out["meta"]["truncated"] is False  # every section fits the budget
    keys = {next(iter(x)) for x in out["results"]}
    assert {"languages", "entrypoints", "indicators", "parse_errors"} <= keys
    entry_section = next(x for x in out["results"] if "entrypoints" in x)
    assert entry_section["entrypoints_total"] == 4
    assert entry_section["entrypoints_truncated"] is False


def test_search_entrypoint_finds_controller(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(tmp_path, "search", "--kind", "entrypoint", db=db)
    assert result.returncode == 0
    assert any("OrderController" in e["fqn"] for e in out["results"])


def test_source_returns_original_lines(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path,
        "source",
        "--symbol",
        "com.example.vuln.OrderController",
        db=db,
    )
    assert result.returncode == 0
    texts = [e["text"] for e in out["results"] if "text" in e]
    assert any("class OrderController" in t for t in texts)


def test_neighbors_depth1(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path,
        "neighbors",
        "--symbol",
        "com.example.vuln.OrderController",
        "--depth",
        "1",
        db=db,
    )
    assert result.returncode == 0
    refs = [e["from_ref"] for e in out["results"]] + [
        e["to_ref"] for e in out["results"]
    ]
    assert "file:src/main/kotlin/com/example/vuln/OrderController.kt" in refs


def test_max_tokens_truncates_with_working_cursor(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path,
        "source",
        "--symbol",
        "com.example.vuln.OrderController",
        "--max-tokens",
        "12",
        db=db,
    )
    assert result.returncode == 0
    assert out["meta"]["truncated"] is True
    cursor = out["meta"]["continuation"]
    assert cursor is not None
    first_lines = {e.get("line_no") for e in out["results"] if "line_no" in e}
    result2, out2 = run_cli(
        tmp_path,
        "source",
        "--symbol",
        "com.example.vuln.OrderController",
        "--max-tokens",
        "12",
        "--continuation",
        json.dumps(cursor),
        db=db,
    )
    assert result2.returncode == 0
    second_lines = {e.get("line_no") for e in out2["results"] if "line_no" in e}
    assert first_lines.isdisjoint(second_lines)
    assert 1 not in second_lines  # no overlap with the first window


def test_affected_after_commit(tmp_path):
    scratch = tmp_path / "scratch"
    shutil.copytree(FIXTURE, scratch)

    def git(*args):
        subprocess.run(
            ["git", "-C", str(scratch), *args], check=True, capture_output=True
        )

    git("init", "-q")
    git("config", "user.email", "t@t.ir")
    git("config", "user.name", "T T")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    db = tmp_path / "i.db"
    build(db, root=scratch)
    new = scratch / "src/main/kotlin/com/example/vuln/NewController.kt"
    new.write_text(
        "package com.example.vuln\n\n"
        "import org.springframework.web.bind.annotation.GetMapping\n"
        "import org.springframework.web.bind.annotation.RestController\n\n"
        "@RestController\n"
        "class NewController {\n\n"
        '    @GetMapping("/api/new")\n'
        '    fun newEndpoint(): String = "new"\n'
        "}\n"
    )
    git("add", ".")
    git("commit", "-q", "-m", "add controller")
    build(db, root=scratch)
    result, out = run_cli(
        tmp_path, "affected", "--base", "HEAD~1", "--head", "HEAD", db=db
    )
    assert result.returncode == 0
    names = [s for e in out["results"] for s in e["symbol_fqns"]]
    assert any("NewController" in n for n in names)


def test_traversal_rejected(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path, "source", "--symbol", "../../etc/passwd", db=db
    )
    assert result.returncode != 0
    assert "error" in out
    result2, out2 = run_cli(tmp_path, "tree", "--path", "../outside", db=db)
    assert result2.returncode != 0
    assert "error" in out2


def test_list_command_cursor_round_trip(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path, "search", "--kind", "entrypoint", "--max-tokens", "80", db=db
    )
    assert result.returncode == 0
    assert out["meta"]["truncated"] is True
    cursor = out["meta"]["continuation"]
    assert cursor is not None
    pages = [e["fqn"] for e in out["results"]]
    for _ in range(20):  # safety bound; the fixture has 4 entrypoints
        if cursor is None:
            break
        result, out = run_cli(
            tmp_path,
            "search",
            "--kind",
            "entrypoint",
            "--max-tokens",
            "80",
            "--continuation",
            json.dumps(cursor),
            db=db,
        )
        assert result.returncode == 0
        pages.extend(e["fqn"] for e in out["results"])
        cursor = out["meta"]["continuation"]
    full_result, full = run_cli(
        tmp_path,
        "search",
        "--kind",
        "entrypoint",
        "--max-tokens",
        "100000",
        db=db,
    )
    all_fqns = [e["fqn"] for e in full["results"]]
    assert pages == all_fqns
    assert len(set(pages)) == len(pages)


def test_tree_depth_bounded_honest(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path, "tree", "--path", "src", "--depth", "6", "--max-tokens", "500", db=db
    )
    assert result.returncode == 0
    assert out["meta"]["truncated"] is True
    result2, out2 = run_cli(
        tmp_path, "tree", "--depth", "1", "--max-tokens", "100000", db=db
    )
    assert result2.returncode == 0
    assert out2["meta"]["truncated"] is False


def test_build_missing_root_fails(tmp_path):
    db = tmp_path / "i.db"
    result, out = run_cli(
        tmp_path, "build", "--root", str(tmp_path / "nope"), db=db
    )
    assert result.returncode != 0
    assert "error" in out


def test_source_flags_stale_content(tmp_path):
    scratch = tmp_path / "scratch"
    shutil.copytree(FIXTURE, scratch)
    db = tmp_path / "i.db"
    build(db, root=scratch)
    result, out = run_cli(
        tmp_path,
        "source",
        "--symbol",
        "com.example.vuln.OrderController",
        db=db,
    )
    assert result.returncode == 0
    assert not any("stale" in e for e in out["results"])
    target = scratch / "src/main/kotlin/com/example/vuln/OrderController.kt"
    target.write_text(target.read_text() + "\n// changed after snapshot\n")
    result2, out2 = run_cli(
        tmp_path,
        "source",
        "--symbol",
        "com.example.vuln.OrderController",
        db=db,
    )
    assert result2.returncode == 0
    assert any(e.get("stale") is True for e in out2["results"])


def test_search_bean_kind(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(tmp_path, "search", "--kind", "bean", db=db)
    assert result.returncode == 0, result.stderr
    beans = [e["bean"] for e in out["results"]]
    assert "orderController" in beans
    assert "webhookController" in beans


def test_neighbors_include_spring_edges(tmp_path):
    db = tmp_path / "i.db"
    build(db)
    result, out = run_cli(
        tmp_path,
        "neighbors",
        "--symbol",
        "com.example.vuln.OrderController",
        "--depth",
        "2",
        db=db,
    )
    assert result.returncode == 0
    kinds = {e["kind"] for e in out["results"]}
    assert {"declares_bean", "injects", "routes"} <= kinds
    injects = [e for e in out["results"] if e["kind"] == "injects"]
    assert any(e["to_ref"] == "bean:orderRepository" for e in injects)
    assert all(e["method"] in ("syntax", "name-resolved") for e in out["results"])
