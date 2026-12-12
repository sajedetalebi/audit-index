import json

from dataclasses import dataclass, field
from pathlib import Path

USAGE_FIELDS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


@dataclass
class ToolUse:
    name: str
    input: dict


@dataclass
class MessageRecord:
    type: str
    role: str
    model: str | None
    timestamp: str | None
    usage: dict
    tool_uses: list[ToolUse] = field(default_factory=list)
    text: str = ""


@dataclass
class SessionRecord:
    session_id: str
    path: Path
    is_sidechain: bool
    messages: list[MessageRecord] = field(default_factory=list)
    malformed_lines: int = 0


@dataclass
class RunRecord:
    session_id: str
    parent: SessionRecord
    agents: dict[str, SessionRecord]
    unmatched_agent_files: list[Path]


def _extract_usage(message: dict) -> dict:
    usage = message.get("usage") or {}
    return {k: usage.get(k, 0) for k in USAGE_FIELDS} | {
        "thinking_tokens": (usage.get("output_tokens_details") or {}).get(
            "thinking_tokens", 0
        )
    }


def _extract_content(message: dict):
    content = message.get("content")
    if isinstance(content, str):
        return content, [], content
    if not isinstance(content, list):
        return None, [], ""
    tool_uses = [
        ToolUse(name=b.get("name"), input=b.get("input") or {})
        for b in content
        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name")
    ]
    text = "".join(
        b.get("text", "")
        for b in content
        if isinstance(b, dict) and b.get("type") == "text"
    )
    return content, tool_uses, text


def load_session(path: Path) -> SessionRecord:
    session = SessionRecord(
        session_id=path.stem, path=path, is_sidechain=False
    )
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                session.malformed_lines += 1
                continue
            mtype = obj.get("type")
            if mtype not in ("user", "assistant"):
                continue
            if obj.get("isSidechain"):
                session.is_sidechain = True
            message = obj.get("message") or {}
            content, tool_uses, text = _extract_content(message)
            session.messages.append(
                MessageRecord(
                    type=mtype,
                    role=message.get("role") or mtype,
                    model=message.get("model"),
                    timestamp=obj.get("timestamp"),
                    usage=_extract_usage(message) if mtype == "assistant" else {},
                    tool_uses=tool_uses,
                    text=text,
                )
            )
    return session


def _agent_id_from_filename(path: Path) -> str:
    return path.name.removeprefix("agent-").removesuffix(".jsonl")


def load_run(sessions_dir: Path, session_id: str) -> RunRecord:
    parent = load_session(sessions_dir / f"{session_id}.jsonl")
    subagents_dir = sessions_dir / session_id / "subagents"
    agent_files = sorted(subagents_dir.glob("agent-*.jsonl")) if subagents_dir.is_dir() else []

    # Link by agentId: the parent transcript's tool-result content carries
    # the ids it dispatched ("agentId: a0001..."). Search the raw text so
    # linkage survives message-shape changes in transcript formats.
    parent_text = parent.path.read_text(encoding="utf-8", errors="replace")
    agents: dict[str, SessionRecord] = {}
    unmatched: list[Path] = []
    for f in agent_files:
        agent_id = _agent_id_from_filename(f)
        record = load_session(f)
        if agent_id in parent_text:
            agents[agent_id] = record
        else:
            unmatched.append(f)
    return RunRecord(
        session_id=session_id,
        parent=parent,
        agents=agents,
        unmatched_agent_files=unmatched,
    )
