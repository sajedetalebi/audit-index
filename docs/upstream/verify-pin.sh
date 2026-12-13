#!/usr/bin/env bash
# Verify a local copy of the Cloudflare security-audit skill against the
# pinned upstream commit (git blob comparison, sha256 of file content).
#
# Usage: docs/upstream/verify-pin.sh [SKILL_DIR]
#   SKILL_DIR defaults to ~/.claude/skills/security-audit
set -euo pipefail

PINNED_COMMIT="c1c8a8c1471069fb0e188eeaff69b8e8db6564a8"
UPSTREAM_REPO="https://github.com/cloudflare/security-audit-skill"
UPSTREAM_SUBDIR="skills/security-audit"

skill_dir="${1:-$HOME/.claude/skills/security-audit}"
skill_dir="$(cd "$skill_dir" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "fetching upstream at pinned commit ${PINNED_COMMIT}..."
git init -q "$tmp/upstream"
git -C "$tmp/upstream" fetch -q --depth 1 "$UPSTREAM_REPO" "$PINNED_COMMIT"
git -C "$tmp/upstream" checkout -q --detach FETCH_HEAD

matches=0
mismatches=0
missing=0
for f in "$skill_dir"/*; do
    [ -f "$f" ] || continue
    name="$(basename "$f")"
    upstream_file="$tmp/upstream/$UPSTREAM_SUBDIR/$name"
    if [ ! -f "$upstream_file" ]; then
        echo "MISSING upstream: $name"
        missing=$((missing + 1))
        continue
    fi
    local_hash="$(shasum -a 256 "$f" | cut -d' ' -f1)"
    upstream_hash="$(shasum -a 256 "$upstream_file" | cut -d' ' -f1)"
    if [ "$local_hash" = "$upstream_hash" ]; then
        matches=$((matches + 1))
    else
        echo "MISMATCH: $name"
        mismatches=$((mismatches + 1))
    fi
done

total=$((matches + mismatches + missing))
echo "compared $total files: $matches match, $mismatches mismatch, $missing missing"
if [ "$matches" -eq "$total" ]; then
    echo "OK: $total/$total files match commit $PINNED_COMMIT"
    exit 0
fi
echo "FAIL: local copy does not match the pinned commit"
exit 1
