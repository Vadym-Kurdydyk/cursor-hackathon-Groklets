#!/usr/bin/env bash
# Offline fallback for 12:00 (no GitHub needed): copy this kit into a fresh local folder.
# Usage: scripts/new_project.sh <folder>      (relative paths are created next to the kit)
# Copies everything except .git, .venv, logs, caches and any real env file, then:
# git init -> bootstrap.sh (uv sync, hooks, doctor). Prefer scripts/start_project.sh (GitHub template).
set -euo pipefail
dest="${1:-}"
[ -n "$dest" ] || { echo "usage: $0 <new-folder>" >&2; exit 1; }
kit="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "$dest" in /*) ;; *) dest="$(dirname "$kit")/$dest" ;; esac
[ ! -e "$dest" ] || { echo "already exists: $dest" >&2; exit 1; }

mkdir -p "$dest"
# tar with excludes works on Linux + macOS without rsync
tar -C "$kit" \
  --exclude='./.git' --exclude='./.venv' --exclude='*.log' --exclude='__pycache__' \
  --exclude='./.pytest_cache' --exclude='node_modules' \
  --exclude='./.env' --exclude='./.env.local' --exclude='./.claude/settings.local.json' \
  -cf - . | tar -C "$dest" -xf -
# belt and braces: never carry a real env file over
find "$dest" -maxdepth 1 -name '.env*' ! -name '.env.example' -exec rm -f {} +

cd "$dest"
git init -q -b main
./bootstrap.sh --skip-global
echo
echo "New project ready: $dest"
