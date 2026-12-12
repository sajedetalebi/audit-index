from collections import Counter
from dataclasses import dataclass, field

from audit_trace.transcript import (
    RunRecord,
    SessionRecord,
    USAGE_FIELDS,
    load_session,
)


def _session_metrics(session: SessionRecord) -> dict:
    totals = {k: 0 for k in USAGE_FIELDS}
    thinking = 0
    model = None
    for m in session.messages:
        if m.usage:
            for k in USAGE_FIELDS:
                totals[k] += m.usage.get(k, 0)
            thinking += m.usage.get("thinking_tokens", 0)
            if m.model:
                model = m.model
    return {
        "session_id": session.session_id,
        "is_sidechain": session.is_sidechain,
        "model": model,
        **totals,
        "thinking_tokens": thinking,
        "total": sum(totals.values()),
        "malformed_lines": session.malformed_lines,
    }


@dataclass
class MetricsRecord:
    sessions: dict[str, dict] = field(default_factory=dict)
    totals: dict = field(default_factory=dict)
    read_summary: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "sessions": self.sessions,
            "totals": self.totals,
            "read_summary": self.read_summary,
        }


def aggregate_metrics(run: RunRecord) -> MetricsRecord:
    ordered = [("parent", run.parent, True)] + [
        (agent_id, session, True) for agent_id, session in sorted(run.agents.items())
    ]
    for path in run.unmatched_agent_files:
        ordered.append((path.stem, _load_unmatched(path), False))

    record = MetricsRecord()
    per_file: Counter[str] = Counter()
    total_read_events = 0
    for key, session, linked in ordered:
        metrics = _session_metrics(session)
        metrics["linked"] = linked
        record.sessions[key] = metrics
        for m in session.messages:
            for tu in m.tool_uses:
                if tu.name == "Read" and "file_path" in tu.input:
                    per_file[tu.input["file_path"]] += 1
                    total_read_events += 1

    record.totals = {
        k: sum(s[k] for s in record.sessions.values())
        for k in list(USAGE_FIELDS) + ["thinking_tokens", "total"]
    }
    unique_files = len(per_file)
    record.read_summary = {
        "unique_files": unique_files,
        "total_read_events": total_read_events,
        "repeated_read_events": total_read_events - unique_files,
        "per_file": dict(per_file),
    }
    return record


def _load_unmatched(path):
    return load_session(path)
