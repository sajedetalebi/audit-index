from collections import Counter

from dataclasses import dataclass, field

from pathlib import Path


@dataclass
class Adjudication:
    tp: list[str] = field(default_factory=list)  # label ids
    fp: list[str] = field(default_factory=list)  # finding fingerprints
    fn: list[str] = field(default_factory=list)  # label ids
    disputed: list[str] = field(default_factory=list)  # "finding:<fp>" / "label:<id>"
    severity_tp: dict[str, int] = field(default_factory=dict)


def _first_token(title: str) -> str:
    word = title.strip().split()[0]
    return word.rstrip(":").lower()


def _file_hit(finding: dict, label: dict) -> bool:
    files = finding.get("files") or []
    return any(
        label["file"] in str(p)
        or str(p).endswith(label["file"])
        or Path(str(p)).stem == label["class_name"]
        for p in files
    )


def _matches(finding: dict, label: dict) -> bool:
    title = finding.get("title", "")
    named = label["class_name"] in title
    keyword = _first_token(label["title"]) in title.lower()
    files = finding.get("files") or []
    stem_match = any(
        Path(str(p)).stem == label["class_name"] for p in files
    )
    if not files:
        # no location evidence: match on text only, ambiguity handled below
        return named or keyword
    if named or keyword:
        return _file_hit(finding, label)
    return stem_match


def match_findings(findings: list[dict], labels: list[dict]) -> Adjudication:
    """Root-cause matching against hidden labels. Ambiguous matches go to
    `disputed` and are resolved by a separate adjudication prompt — the
    harness never guesses."""
    matches: dict[str, list[str]] = {}
    for f in findings:
        matches[f["fingerprint"]] = [
            l["id"] for l in labels if _matches(f, l)
        ]

    disputed_fps = {fp for fp, ids in matches.items() if len(ids) >= 2}
    disputed_touched_labels = {
        lid for fp in disputed_fps for lid in matches[fp]
    }
    label_hits: dict[str, list[str]] = {}
    for fp, ids in matches.items():
        if fp in disputed_fps:
            continue
        for lid in ids:
            label_hits.setdefault(lid, []).append(fp)
    disputed_labels = {lid for lid, fps in label_hits.items() if len(fps) >= 2}

    tp = [
        lid
        for lid, fps in label_hits.items()
        if fps and lid not in disputed_labels
    ]
    fp_list = [fp for fp, ids in matches.items() if not ids]
    fn = [
        l["id"]
        for l in labels
        if l["id"] not in tp
        and l["id"] not in disputed_labels
        and l["id"] not in disputed_touched_labels
    ]
    disputed = sorted(
        [f"finding:{fp}" for fp in disputed_fps]
        + [f"label:{lid}" for lid in disputed_labels]
    )

    severity_tp: Counter[str] = Counter()
    for fp, ids in matches.items():
        if len(ids) != 1 or fp in disputed_fps:
            continue
        if ids[0] in disputed_labels:
            continue
        finding = next(f for f in findings if f["fingerprint"] == fp)
        severity_tp[str(finding.get("severity", "unspecified"))] += 1

    return Adjudication(
        tp=tp, fp=fp_list, fn=fn, disputed=disputed, severity_tp=dict(severity_tp)
    )
