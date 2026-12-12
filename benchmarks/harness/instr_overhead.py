"""Measure how much of an agent's context is skill instruction text.

For each skill file, split into line chunks and count the bytes of
chunks that appear verbatim in the session's user-message text. The
cache-read attribution is an estimate: share × cache_read_input_tokens.
"""

from audit_trace.transcript import SessionRecord

CHUNK_LINES = 64


def _chunks(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    return ["".join(lines[i : i + CHUNK_LINES]) for i in range(0, len(lines), CHUNK_LINES)]


def _user_text(session: SessionRecord) -> str:
    parts = []
    for m in session.messages:
        if m.type == "user" and m.text:
            parts.append(m.text)
    return "\n".join(parts)


def measure_instruction_share(
    session: SessionRecord, skill_files: dict[str, str]
) -> dict:
    text = _user_text(session)
    total_bytes = len(text.encode("utf-8", errors="replace"))
    matched_bytes = 0
    per_file: dict[str, int] = {}
    for name, content in skill_files.items():
        file_matched = 0
        for chunk in _chunks(content):
            if chunk and chunk in text:
                file_matched += len(chunk.encode("utf-8", errors="replace"))
        per_file[name] = file_matched
        matched_bytes += file_matched
    share = matched_bytes / total_bytes if total_bytes else 0.0
    cache_read = 0
    for m in session.messages:
        cache_read += m.usage.get("cache_read_input_tokens", 0)
    return {
        "session_id": session.session_id,
        "is_sidechain": session.is_sidechain,
        "total_user_bytes": total_bytes,
        "matched_bytes": matched_bytes,
        "share": round(share, 4),
        "per_file_bytes": per_file,
        "cache_read_instruction_estimate": round(cache_read * share, 1),
    }
