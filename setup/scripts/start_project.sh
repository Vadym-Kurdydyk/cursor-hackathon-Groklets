#!/usr/bin/env bash
# Run at 12:00: create the team's real repo from the hackathon-kit template, clone it, bootstrap it.
# Usage: scripts/start_project.sh <team-repo-name> [template-owner]
#   template-owner defaults to your gh login.  Example: scripts/start_project.sh grok-voice-demo
set -euo pipefail
repo="${1:-}"
[[ "$repo" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "usage: $0 <team-repo-name> [template-owner]" >&2; exit 1; }
command -v gh >/dev/null || { echo "gh CLI missing: https://cli.github.com" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "not logged in: run 'gh auth login'" >&2; exit 1; }
owner="${2:-$(gh api user --jq .login)}"

parent="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"   # create next to the kit folder
cd "$parent"
[ ! -e "$repo" ] || { echo "folder already exists: $parent/$repo" >&2; exit 1; }

gh repo create "$repo" --template "$owner/hackathon-kit" --private --clone
cd "$repo"
# a template copy can lag a few seconds behind; make sure the files arrived
for _ in 1 2 3 4 5; do [ -f bootstrap.sh ] && break; sleep 3; git pull -q 2>/dev/null || true; done
[ -f bootstrap.sh ] || { echo "template files not there yet: cd $parent/$repo && git pull && ./bootstrap.sh" >&2; exit 1; }
./bootstrap.sh
echo
echo "Team repo: https://github.com/$(gh api user --jq .login)/$repo   (local: $parent/$repo)"
echo "Invite teammates: scripts/invite.sh <github-user>..."
