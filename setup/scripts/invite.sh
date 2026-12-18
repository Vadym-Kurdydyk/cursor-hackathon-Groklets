#!/usr/bin/env bash
# Add teammates as collaborators (push access) to the CURRENT repo (run inside the team repo).
# Usage: scripts/invite.sh <github-user> [<github-user>...]
# Override the target with REPO=owner/name scripts/invite.sh alice bob
set -euo pipefail
[ $# -ge 1 ] || { echo "usage: $0 <github-user>..." >&2; exit 1; }
repo="${REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
case "$repo" in */hackathon-kit) echo "refusing: this is the kit template, run inside the team repo" >&2; exit 1 ;; esac
for user in "$@"; do
  [[ "$user" =~ ^[A-Za-z0-9-]+$ ]] || { echo "skip invalid username: $user" >&2; continue; }
  gh api -X PUT "repos/$repo/collaborators/$user" -f permission=push >/dev/null
  echo "invited $user to $repo (push). They must accept: https://github.com/$repo/invitations"
done
