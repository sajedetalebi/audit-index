#!/usr/bin/env bash
# 2-run matrix (user-approved 2026-12-12): A x1 then D x1, standard
# profile, budget 10, --permission-mode bypassPermissions. Sequential.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$here/.." && pwd)"
cd "$repo_root"
runs="$repo_root/benchmarks/runs"
mkdir -p "$runs"

for variant in A D; do
  echo "=== matrix run: $variant ==="
  ~/.local/bin/uv run python -m benchmarks.run_matrix \
    --variant "$variant" --runs-dir "$runs" \
    --claude claude --timeout-sec 5400 \
    --permission-mode bypassPermissions || true
done
echo "=== matrix done ==="
