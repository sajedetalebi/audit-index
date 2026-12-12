#!/usr/bin/env bash
# Fake claude for harness tests. Env:
#   FAKE_PROJECTS  projects dir to write a session transcript into
#   FAKE_OUT       output dir to create run artifacts in
#   FAKE_SKILL     cloudflare|bughunter (artifact kind)
#   FAKE_EXIT      exit code (default 0)
set -euo pipefail

projects="${FAKE_PROJECTS:?}"
out="${FAKE_OUT:?}"
skill="${FAKE_SKILL:-cloudflare}"
exit_code="${FAKE_EXIT:-0}"

ts="$(date +%s%N)"
sess_dir="$projects/fake-$ts"
mkdir -p "$sess_dir"
cat > "$sess_dir/session-$ts.jsonl" <<EOF
{"type":"user","sessionId":"fake","message":{"role":"user","content":[{"type":"text","text":"audit the fixture"}]}}
{"type":"assistant","sessionId":"fake","message":{"model":"deepseek-v4-pro","role":"assistant","content":[{"type":"tool_use","id":"t1","name":"Read","input":{"file_path":"src/a.kt","offset":1,"limit":40}}],"usage":{"input_tokens":100,"cache_creation_input_tokens":0,"cache_read_input_tokens":50,"output_tokens":25,"output_tokens_details":{"thinking_tokens":10}}}}
EOF

mkdir -p "$out"
if [ "$skill" = "cloudflare" ]; then
  cat > "$out/run-metadata.json" <<'EOF'
{"profile": "quick", "run_status": "complete", "budget": 8}
EOF
  cat > "$out/findings.json" <<'EOF'
[{"verdict":"confirmed","fingerprint":"fp1","title":"IDOR: missing ownership check","description":"orders readable by id","root_cause":"no check","trace":[{"kind":"entrypoint","file":"src/main/kotlin/com/example/vuln/OrderController.kt"}]}]
EOF
else
  cat > "$out/REPORT.md" <<'EOF'
# BugHunter Report

## Findings

### 1. IDOR: missing ownership check
No ownership check in OrderController.kt:11 lets any user read orders by id.

### 2. Hardcoded signing secret
TokenService.kt:9 holds a hardcoded HMAC secret committed to the repository.
EOF
fi
exit "$exit_code"
