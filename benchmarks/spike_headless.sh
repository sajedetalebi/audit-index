#!/usr/bin/env bash
# Headless dispatch spike: Cloudflare security-audit (quick, budget 8) and
# Claude-BugHunter (static-repo pass, cap 20 agents) on the planted fixture.
# Records per-run session manifests for audit-trace. LABELS.md stays hidden.
# User-approved 2026-12-12: --permission-mode bypassPermissions, fixture-only.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$here/.." && pwd)"
FIXTURE="$repo_root/fixtures/vuln-spring-kotlin"
OUT="$repo_root/benchmarks/spike/output"
OUT_BH="$repo_root/benchmarks/spike/output-bh"
PROJECTS="$HOME/.claude/projects"
SCRATCH="$(mktemp -d)"
mkdir -p "$OUT" "$OUT_BH"
rm -f "$here/spike-sessions.txt"
echo "scratch: $SCRATCH" > "$here/spike-sessions.txt"

# --- staged fixture: git-pinned, labels hidden -------------------------------
FIX="$SCRATCH/fixture"
mkdir -p "$FIX"
cp -R "$FIXTURE/." "$FIX/"
rm -f "$FIX/LABELS.md"
git -C "$FIX" init -q
git -C "$FIX" config user.email "spike@local"
git -C "$FIX" config user.name "Spike"
git -C "$FIX" add -A
git -C "$FIX" commit -qm "fixture snapshot"
SRC_REF="$(git -C "$FIX" rev-parse HEAD)"
echo "src_ref: $SRC_REF" >> "$here/spike-sessions.txt"

mark() { touch "$SCRATCH/mark"; }
new_sessions() { find "$PROJECTS" -name "*.jsonl" -newer "$SCRATCH/mark" 2>/dev/null | sort; }

# --- run 1: Cloudflare -------------------------------------------------------
mark
cat > "$SCRATCH/prompt-cf.md" <<EOF
You are coordinating a security audit run. Load the "security-audit" skill via the Skill tool and run its complete full-audit workflow.

Target repository root under review: $FIX
Repo name: vuln-spring-kotlin-spike
Source ref: $SRC_REF (worktree clean, freshly committed fixture)
Run profile: quick.
Budget: 8 agent invocations — record "budget": 8 in run-metadata.json.
Output directory: $OUT — write all run files there.

Follow the skill's phases exactly: reconnaissance, one hunter wave, one final coverage-critic pass, candidate validation, findings.json, final record verification, and reports. Keep the skill's write isolation, sandbox, and no-live-target rules. This is a controlled fixture with planted vulnerabilities; no production systems exist.
EOF
echo "=== run 1: cloudflare quick ==="
start=$(date +%s)
(cd "$FIX" && claude -p "$(cat "$SCRATCH/prompt-cf.md")" --permission-mode bypassPermissions --model deepseek-v4-pro) > "$SCRATCH/run-cf.log" 2>&1 || true
dur1=$(( $(date +%s) - start ))
echo "run1_duration_sec: $dur1" >> "$here/spike-sessions.txt"
{ echo "--- run1 (cloudflare) sessions:"; new_sessions; } >> "$here/spike-sessions.txt"

# --- run 2: BugHunter --------------------------------------------------------
mark
cat > "$SCRATCH/prompt-bh.md" <<EOF
You are coordinating a static security review of a controlled fixture repository using the Claude-BugHunter plugin skills.

Engagement type (bb-methodology PART 0): Internal audit — static greybox, own code, read-only. No live requests anywhere; the plugin's live-target payload phases are skipped by policy.

Target: $FIX
Run the plugin's per-class hunt workflow: load bb-methodology, then dispatch agents for each relevant hunt-* skill against the code — at minimum: hunt-idor, hunt-api-misconfig, hunt-jwt-crypto, hunt-ssrf, hunt-sqli, hunt-auth-bypass, hunt-open-redirect, hunt-deserialization, hunt-springboot, hunt-source-leak, hunt-xss, hunt-file-upload, hunt-cors, hunt-host-header, hunt-xxe, hunt-race-condition, hunt-business-logic, hunt-exceptional-conditions. Every candidate must be verified by direct code reads at file:line. Apply triage-validation's 7-Question Gate to each candidate before reporting.

Use at most 20 agent invocations total.
Write the final report in the plugin's impact-first format to: $OUT_BH/REPORT.md
EOF
echo "=== run 2: bughunter ==="
start=$(date +%s)
(cd "$FIX" && claude -p "$(cat "$SCRATCH/prompt-bh.md")" --permission-mode bypassPermissions --model deepseek-v4-pro) > "$SCRATCH/run-bh.log" 2>&1 || true
dur2=$(( $(date +%s) - start ))
echo "run2_duration_sec: $dur2" >> "$here/spike-sessions.txt"
{ echo "--- run2 (bughunter) sessions:"; new_sessions; } >> "$here/spike-sessions.txt"

echo "=== spike done; scratch kept at $SCRATCH (logs there) ==="
