from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vuln-spring-kotlin"


def _labels():
    rows = []
    for line in (FIXTURE / "LABELS.md").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        assert len(parts) == 4, f"malformed label row: {line}"
        rows.append(parts)
    return rows


def test_planted_count():
    rows = [r for r in _labels() if r[0].startswith("VULN-")]
    assert len(rows) == 5


def test_labels_reference_real_locations():
    for vuln_id, cls, loc, _title in _labels():
        rel, lineno = loc.split(":")
        target = FIXTURE / rel
        assert target.is_file(), f"{vuln_id}: missing file {rel}"
        lines = target.read_text().splitlines()
        lineno = int(lineno)
        assert lineno <= len(lines), f"{vuln_id}: line {lineno} past end of {rel}"
        assert cls in lines[lineno - 1], (
            f"{vuln_id}: line {lineno} of {rel} does not contain {cls}: "
            f"{lines[lineno - 1]!r}"
        )
