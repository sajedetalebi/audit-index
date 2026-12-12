import json

from pathlib import Path

from audit_trace.transcript import load_session
from benchmarks.harness.instr_overhead import measure_instruction_share

SNIPPET = (
    "def fake_skill_marker():\n"
    "    return 'this snippet is unique to the fake skill'\n"
    "    # 200 bytes of synthetic skill content follows\n"
    "    pass\n"
)


def _session(path: Path, cache_read: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    padding = "x" * 800
    lines = [
        json.dumps(
            {
                "type": "user",
                "sessionId": "s",
                "isSidechain": True,
                "agentId": "a1",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": padding},
                        {"type": "text", "text": SNIPPET},
                    ],
                },
            }
        ),
        json.dumps(
            {
                "type": "assistant",
                "sessionId": "s",
                "isSidechain": True,
                "agentId": "a1",
                "message": {
                    "model": "m",
                    "role": "assistant",
                    "content": [{"type": "text", "text": "ok"}],
                    "usage": {
                        "input_tokens": 10,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": cache_read,
                        "output_tokens": 5,
                        "output_tokens_details": {"thinking_tokens": 0},
                    },
                },
            }
        ),
    ]
    path.write_text("\n".join(lines))
    return path


def test_share_computed(tmp_path):
    session = load_session(_session(tmp_path / "s.jsonl", cache_read=1000))
    skill_files = {"fake.md": SNIPPET}
    result = measure_instruction_share(session, skill_files)
    assert abs(result["matched_bytes"] - len(SNIPPET.encode())) <= 10
    total = 800 + len(SNIPPET)
    expected_share = len(SNIPPET.encode()) / total
    assert abs(result["share"] - expected_share) < 0.01


def test_cache_read_attribution(tmp_path):
    session = load_session(_session(tmp_path / "s.jsonl", cache_read=1000))
    result = measure_instruction_share(session, {"fake.md": SNIPPET})
    assert "cache_read_instruction_estimate" in result
    expected = 1000 * result["share"]
    assert abs(result["cache_read_instruction_estimate"] - expected) < 1
