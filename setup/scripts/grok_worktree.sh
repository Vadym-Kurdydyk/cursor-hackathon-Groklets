#!/usr/bin/env bash
# Create a separate git worktree for Grok Build: ../<repo>-grok-<name> on branch grok/<name>.
# Usage: scripts/grok_worktree.sh <name>     then: cd ../<repo>-grok-<name> && grok
set -euo pipefail
name="${1:-}"
if [[ ! "$name" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "usage: $0 <name>   (letters, digits, . _ - only)" >&2
  exit 1
fi
root="$(git rev-parse --show-toplevel)"
kit_rel="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && git rev-parse --show-prefix)"   # e.g. "setup/" or ""
repo="$(basename "$root")"
dest="$(dirname "$root")/${repo}-grok-${name}"
branch="grok/${name}"
if [ -e "$dest" ]; then
  echo "worktree already exists: $dest" >&2
  exit 1
fi
git -C "$root" worktree add -b "$branch" "$dest"
# The env file is untracked, so the new worktree lacks it: symlink it so keys live in one place.
if [ -f "$root/$kit_rel.env" ] && [ ! -e "$dest/$kit_rel.env" ]; then
  ln -s "$root/$kit_rel.env" "$dest/$kit_rel.env"
fi
(cd "$dest/$kit_rel" && uv sync --frozen -q)
echo
echo "Worktree ready: $dest  (branch $branch)"
echo "  cd \"$dest/$kit_rel\" && grok --trust && grok"
echo "Merge back via git:  git switch main && git merge --ff-only $branch   (or open a PR)"
echo "Remove when done:    git worktree remove \"$dest\" && git branch -d $branch"
