#!/usr/bin/env bash
set -euo pipefail

# Install skills from claude-local-ops-skills into local agent skill directories via symlinks.
# Usage:
#   ./scripts/install.sh                          # install all skills into ~/.agents/skills + ~/.claude/skills + ~/.codex/skills
#   ./scripts/install.sh claude-domain-email      # install specific skill(s) only

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_DIR="$REPO_ROOT/skills"

TARGETS=(
  "$HOME/.agents/skills"
  "$HOME/.claude/skills"
  "$HOME/.codex/skills"
)

if [ "$#" -gt 0 ]; then
  SELECTED=("$@")
else
  SELECTED=()
  for d in "$SKILLS_DIR"/*; do
    [ -d "$d" ] && [ -f "$d/SKILL.md" ] && SELECTED+=("$(basename "$d")")
  done
fi

for target_root in "${TARGETS[@]}"; do
  mkdir -p "$target_root"
done

for name in "${SELECTED[@]}"; do
  src="$SKILLS_DIR/$name"
  if [ ! -f "$src/SKILL.md" ]; then
    echo "SKIP: $name (missing $src/SKILL.md)" >&2
    continue
  fi
  for target_root in "${TARGETS[@]}"; do
    dst="$target_root/$name"
    if [ -L "$dst" ]; then
      rm -f "$dst"
    elif [ -e "$dst" ]; then
      echo "KEEP existing non-symlink directory: $dst (move/remove manually to replace)"
      continue
    fi
    ln -s "$src" "$dst"
    echo "LINKED: $dst -> $src"
  done
done
