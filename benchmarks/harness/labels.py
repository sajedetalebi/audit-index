from pathlib import Path


def load_labels(path: Path) -> list[dict]:
    """Parse the fixture LABELS.md format:

    VULN-<n> | <ClassName> | <rel/path>:<line> | <title>

    Returns rows as {id, class_name, file, line, title}.
    """
    labels = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        vid, cls, loc, title = [p.strip() for p in line.split("|")]
        rel, lineno = loc.rsplit(":", 1)
        labels.append(
            {
                "id": vid,
                "class_name": cls,
                "file": rel,
                "line": int(lineno),
                "title": title,
            }
        )
    return labels
