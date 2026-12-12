from benchmarks.harness.adjudicate import match_findings
from benchmarks.harness.labels import load_labels

LABELS = [
    {
        "id": "VULN-1",
        "class_name": "OrderController",
        "file": "src/main/kotlin/com/example/vuln/OrderController.kt",
        "line": 8,
        "title": "IDOR: order endpoint missing ownership check",
    },
    {
        "id": "VULN-2",
        "class_name": "ProfileController",
        "file": "src/main/kotlin/com/example/vuln/ProfileController.kt",
        "line": 8,
        "title": "Mass assignment: entity bound directly from request body",
    },
    {
        "id": "VULN-3",
        "class_name": "TokenService",
        "file": "src/main/kotlin/com/example/vuln/TokenService.kt",
        "line": 7,
        "title": "Hardcoded JWT/HMAC signing secret in source",
    },
]


def _finding(fp, title, files, severity="high"):
    return {
        "fingerprint": fp,
        "title": title,
        "files": files,
        "severity": severity,
    }


def test_exact_match_is_tp():
    findings = [
        _finding(
            "fp1",
            "IDOR in OrderController: orders readable by any id",
            ["src/main/kotlin/com/example/vuln/OrderController.kt"],
            "high",
        )
    ]
    a = match_findings(findings, LABELS)
    assert a.tp == ["VULN-1"]
    assert a.fp == []
    assert a.fn == ["VULN-2", "VULN-3"]
    assert a.disputed == []


def test_wrong_file_is_fp():
    findings = [
        _finding(
            "fpX",
            "IDOR in SomeOtherClass",
            ["src/main/kotlin/com/example/vuln/UserController.kt"],
        )
    ]
    a = match_findings(findings, LABELS)
    assert a.tp == []
    assert a.fp == ["fpX"]
    assert a.fn == ["VULN-1", "VULN-2", "VULN-3"]


def test_missing_finding_is_fn():
    a = match_findings([], LABELS)
    assert a.fn == ["VULN-1", "VULN-2", "VULN-3"]


def test_ambiguous_goes_to_disputed():
    findings = [
        _finding(
            "fp2",
            "IDOR in OrderController and mass assignment in ProfileController",
            [
                "src/main/kotlin/com/example/vuln/OrderController.kt",
                "src/main/kotlin/com/example/vuln/ProfileController.kt",
            ],
        )
    ]
    a = match_findings(findings, LABELS)
    assert a.tp == []
    assert "finding:fp2" in a.disputed
    assert "VULN-1" not in a.fn  # disputed, not cleanly missing


def test_same_class_name_two_files_disputed():
    labels = [
        {
            "id": "VULN-1",
            "class_name": "OrderController",
            "file": "a/OrderController.kt",
            "line": 1,
            "title": "IDOR: order endpoint missing ownership check",
        },
        {
            "id": "VULN-4",
            "class_name": "OrderController",
            "file": "b/OrderController.kt",
            "line": 1,
            "title": "IDOR: order endpoint missing ownership check",
        },
    ]
    findings = [
        _finding("fp3", "IDOR in OrderController: no ownership check", [])
    ]
    a = match_findings(findings, labels)
    assert a.tp == []
    assert "finding:fp3" in a.disputed


def test_severity_tp_counted():
    findings = [
        _finding(
            "fp1",
            "IDOR in OrderController",
            ["src/main/kotlin/com/example/vuln/OrderController.kt"],
            "critical",
        ),
        _finding(
            "fp2",
            "Hardcoded secret in TokenService",
            ["src/main/kotlin/com/example/vuln/TokenService.kt"],
            "critical",
        ),
    ]
    a = match_findings(findings, LABELS)
    assert a.severity_tp == {"critical": 2}


def test_bare_filename_stem_matches():
    # BugHunter-style findings cite bare filenames and endpoint titles
    findings = [
        _finding(
            "BH-5",
            "GET /api/orders/{id} exposes any user's orders without "
            "ownership or auth check",
            ["OrderController.kt"],
        ),
        _finding(
            "BH-6",
            "SQL injection via string-concatenated query",
            ["ReportService.kt"],
        ),
    ]
    labels = [
        {
            "id": "VULN-1",
            "class_name": "OrderController",
            "file": "src/main/kotlin/com/example/vuln/OrderController.kt",
            "line": 8,
            "title": "IDOR: order endpoint missing ownership check",
        },
        {
            "id": "VULN-5",
            "class_name": "ReportService",
            "file": "src/main/kotlin/com/example/vuln/ReportService.kt",
            "line": 5,
            "title": "SQL injection: query built by string concatenation",
        },
    ]
    a = match_findings(findings, labels)
    assert sorted(a.tp) == ["VULN-1", "VULN-5"]
    assert a.fp == []
