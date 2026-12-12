import json
import re

from pathlib import Path

CF_FINDINGS = "findings.json"
BH_REPORT = "REPORT.md"
BH_ID_LINE = re.compile(
    r"^\s*[-*]*\s*([A-Z]\d+)\s*[-—:.)]+\s*(.+)$"
)
BH_FILE = re.compile(r"([\w./-]+\.(?:kt|kts|java|xml|yml|yaml|json|sql|sh))")


def _extract_cloudflare(output_dir: Path) -> list[dict] | None:
    path = output_dir / CF_FINDINGS
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    findings = []
    for item in raw:
        if not isinstance(item, dict) or item.get("verdict") != "confirmed":
            continue
        files = [
            step.get("file", "")
            for step in item.get("trace", [])
            if isinstance(step, dict) and step.get("file")
        ]
        findings.append(
            {
                "fingerprint": item.get("fingerprint", ""),
                "title": " ".join(
                    str(item.get(k, "")) for k in ("title", "description")
                ),
                "files": files,
                "severity": item.get("severity", "unspecified"),
            }
        )
    return findings


def _extract_bughunter(output_dir: Path) -> list[dict] | None:
    path = output_dir / BH_REPORT
    if not path.is_file():
        return None
    findings = []
    for line in path.read_text(errors="replace").splitlines():
        m = BH_ID_LINE.match(line)
        if not m:
            continue
        findings.append(
            {
                "fingerprint": m.group(1),
                "title": m.group(2).strip(),
                "files": BH_FILE.findall(line),
                "severity": "unspecified",
            }
        )
    return findings or None


def extract_findings(output_dir: Path, skill: str) -> list[dict] | None:
    """Findings in a common shape {fingerprint, title, files, severity}.

    Returns None when the output is missing or unparsable — the caller
    marks the run failed, never zero findings.
    """
    if skill == "cloudflare":
        return _extract_cloudflare(output_dir)
    if skill == "bughunter":
        return _extract_bughunter(output_dir)
    return None
