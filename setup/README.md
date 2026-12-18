# Grok Build Hackathon Vienna 2026: team kit

> **In the Groklets repo this kit lives in `setup/`.** Start `claude` and `grok` from inside `setup/` (that is where `CLAUDE.md`, `.claude/`, `.mcp.json` and `.grok/` are), and run every command below from there. The GitHub CI workflow in `setup/.github/` does not run from a subfolder; the local gitleaks pre-commit hook still does.

```bash
gh repo clone <owner>/<repo> && cd <repo>
./bootstrap.sh
uv run python scripts/doctor.py
```

Before cloning you need git, Node.js >= 20, Python >= 3.10, a GitHub account with access to the repo, and
`gh auth login`. bootstrap.sh asks before installing uv, Claude Code, Grok Build or gitleaks (into `~/.local/bin`,
never with sudo), creates an empty secrets file from `.env.example`, and enables the gitleaks pre-commit hook.
**Put your own key in it.** Each teammate uses their own on-site Grok credits. Windows users: run everything
inside WSL.

## Who edits what

| Folder | Owner (one agent at a time) | Contents |
|---|---|---|
| `backend/` | teammate A + their agent | FastAPI, Grok text/voice calls |
| `frontend/` | teammate B + their agent | UI (Gradio or web) |
| `mcp_server/` | teammate C + their agent | MCP tools for Mazed / Claude |
| `scripts/`, config, `CLAUDE.md` | kit owner | change only after telling the team |

- Claim a folder in the team chat before your agent touches it. Two agents never edit the same folder.
- **Grok Build always runs in its own git worktree**: `scripts/grok_worktree.sh <name>` creates
  `../<repo>-grok-<name>` on branch `grok/<name>`. Then `cd` there and run `grok`.
- Claude Code runs in your normal checkout on your own feature branch.

## Branch, commit, merge

```bash
git switch -c feat/<thing>          # one short-lived branch per feature
git add -p && git commit -m "backend: add /voice session endpoint"   # small, frequent commits
git push -u origin feat/<thing>     # Claude asks before every push
gh pr create --fill                 # small PR; or fast-forward merge for tiny changes:
git switch main && git pull --ff-only && git merge --ff-only feat/<thing> && git push
```

- Never force push, never `git reset --hard` shared branches. Both agents are configured to refuse these.
- Commit before any risky change. Pull `main` often (`git pull --rebase` on your own branch only).
- Merge only through git. Never copy files between worktrees.

## Safety in this repo

- `.claude/settings.json` and `.grok/config.toml` deny reading `.env`, `~/.ssh`, private keys, and block `rm -rf`,
  force pushes and global installs. `.claude/hooks/guard.py` adds a second layer for Claude Code.
- Secrets only via `os.getenv` after `load_dotenv()`. Never print or commit them. gitleaks scans every commit and CI.

## Troubleshooting

| Problem | Fix |
|---|---|
| `doctor.py` FAIL on env keys | Fill the secrets file, re-run doctor. Grok checks need credits. |
| Commit refused: "gitleaks not installed" | Re-run `./bootstrap.sh` and accept the gitleaks install |
| Commit refused: leaks found | Remove the secret from the file (use `os.getenv`). Never `--no-verify`. |
| MCP server not listed in Claude | Start `claude` in the repo root and approve the project servers; `/mcp` for apify sign-in |
| `grok` is the wrong tool | `grok --version` must print `grok X.Y.Z (<commit>)`. If not, it's superagent-ai/grok-cli: see bootstrap warning |
| `uv sync --frozen` fails | `git pull` (the lockfile changed), then retry. Never edit `uv.lock` by hand. |
| Shell scripts fail with `\r` errors | Clone inside WSL (not Windows), or `git add --renormalize .` |

More in [RUNBOOK.md](RUNBOOK.md).
