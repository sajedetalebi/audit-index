#!/usr/bin/env bash
set -euo pipefail

skill_dir="${HOME}/.claude/skills/audit-index"
mkdir -p "${skill_dir}"
here="$(cd "$(dirname "$0")" && pwd)"
cp "${here}/adapter-block.md" "${skill_dir}/adapter-block.md"
cp "${here}/SKILL.md" "${skill_dir}/SKILL.md"
echo "installed adapter into ${skill_dir}"
