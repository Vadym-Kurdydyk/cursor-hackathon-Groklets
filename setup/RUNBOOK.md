# RUNBOOK: Grok Build Hackathon Vienna (build 12:00–18:00)

## Morning checklist (before 12:00)
1. `git pull` in the kit, then `uv sync --frozen`.
2. Fill the secrets file with the on-site Grok key (`XAI_API_KEY`) plus `APIFY_TOKEN` etc. if used. Never paste keys into an agent chat.
3. `uv run python scripts/doctor.py`: everything PASS except things you don't use (apify WARN is fine).
4. **Test on the venue Wi-Fi**, especially the `grok: realtime voice (WS)` row. If it fails but the text call passes,
   the network is blocking WebSockets: switch to the **phone hotspot** and re-run doctor.
5. Keep the hotspot ready for the demo itself. Charge the phone.
6. `claude` in the repo: check `/mcp` shows context7, playwright, apify. `grok`: check you're signed in.

## 12:00: start the team repo
```bash
cd ~/Desktop/hackathon-vienna-2026
scripts/start_project.sh <team-repo-name>      # GitHub template -> private repo -> clone -> bootstrap
cd ../<team-repo-name>
scripts/invite.sh <github-user> <github-user>  # teammates accept the invite in their email/GitHub
```
No GitHub? Use the offline copy instead: `scripts/new_project.sh <folder>`.

## Teammates (3 commands)
```bash
gh repo clone <owner>/<team-repo-name> && cd <team-repo-name>
./bootstrap.sh
uv run python scripts/doctor.py
```

## Grok Build
- **Install** (pinned in VERSIONS.md; no sudo): `curl -fsSL https://x.ai/cli/unified/install.sh | bash -s 2.0.21`.
  It installs to `~/.grok/` and links `grok`, `agent`, `gork`, `agent-host` (and `cursor-agent` if that name is free)
  in `~/.local/bin`. It replaces any other `grok` command on PATH, e.g. superagent-ai/grok-cli.
  Set `GROK_DISABLE_AUTOUPDATER=1` to keep the pinned version.
- **Sign in**, either way:
  - Browser (recommended on your own laptop): run `grok`. The browser opens on first launch and you stay signed in.
    On SSH/remote machines: `grok login --device-auth`.
  - API key (CI or headless): `export XAI_API_KEY=...` in your shell before `grok` (Grok Build doesn't read the
    project secrets file). `grok logout` clears the browser session.
- **Start in a worktree** (never in the same checkout Claude is using):
  ```bash
  scripts/grok_worktree.sh voice        # -> ../<repo>-grok-voice on branch grok/voice
  cd ../<repo>-grok-voice && grok
  ```
  **Trust the folder once per checkout/worktree** (grok 2.0.21 has no `--trust` flag: answer the prompt on first `grok` launch; check with `grok inspect`).
  Grok runs project hooks from the **repo root** (`$CLAUDE_PROJECT_DIR` = git root), so the repo has a symlink `.claude/hooks/guard.py -> setup/.claude/hooks/guard.py`; without it Grok blocks every tool.
  Headless: `grok -p --output-format json --permission-mode acceptEdits --max-turns 60 < prompt.txt` (`-p` reads stdin; it can't be combined with `--prompt-file`).
  **Headless runs refuse anything that would need approval**, even with `acceptEdits`: file edits, shell commands outside the
  project allow list, MCP tools and web fetch. Grant exactly what a task needs, scoped to its folder:
  `--allow "Edit(<worktree>/setup/frontend/**)"`, `--allow "Bash(node --check *)"`, `--allow "context7__query-docs"`.
  Web fetch: look the docs up yourself and paste the facts into the prompt. Resume a stopped run with `grok -r <session_id> -p ...`. Until then Grok skips
  project hooks and CLAUDE.md. Once trusted, Grok loads:
  - `.grok/config.toml` (`[permission]`, `[mcp_servers]`)
  - `CLAUDE.md`
  - **`.claude/settings.json`**: its deny/ask rules **and the guard.py PreToolUse hook**. guard.py understands
    Grok's tool names (`run_terminal_command`, `read_file`, `search_replace`, ...).
  - It also imports Claude *user-level* hooks, skills and MCPs (e.g. your token-optimizer hooks, obsidian MCP).
    To turn that off for the event, see `[compat.claude]` in `~/.grok/docs/user-guide/05-configuration.md`.
  - Check what loaded: `grok inspect` (hooks, MCP servers, instructions, trust).
  Merge back via git: commit on `grok/voice`, then PR or `git merge --ff-only grok/voice` on main.
- **Recommended user config** (`~/.grok/config.toml`, yours to edit; `./bootstrap.sh --apply-user-config` does it with a backup):
  ```toml
  [sandbox]
  profile = "workspace"
  ```
  The `workspace` profile does not protect `~/.ssh` by default. For extra safety, add a custom profile in
  `~/.grok/sandbox.toml` with `extends = "workspace"` and `deny = ["**/.env", "**/*.pem", "~/.ssh"]`, then set `profile` to its name.
- **Roll back Grok Build**:
  - Config: restore `~/.grok/config.toml.bak-<timestamp>` (made by `--apply-user-config`), or delete the `[sandbox]` lines.
  - Version: `grok update --version <older>`.
  - Remove completely: `rm ~/.local/bin/{grok,agent,gork,agent-host,cursor-agent}` (only those pointing into `~/.grok`;
    check with `ls -l` first), then `rm -rf ~/.grok`.
  - Worktree: `git worktree remove ../<repo>-grok-<name> && git branch -d grok/<name>`.

## Roll back Claude Code config
The kit never touched `~/.claude` (project files only). A full backup from 2026-12-18 is in
`~/claude-backup-20261218-011741/`. See `RESTORE.md` there (quit Claude first, then copy `dot-claude` back to `~/.claude`
and `dot-claude.json` back to `~/.claude.json`). To drop the kit from a project, delete `.claude/`, `.mcp.json`, `CLAUDE.md`.

## If X breaks
| Symptom | Fix |
|---|---|
| MCP server not connecting | `claude mcp list` in the repo root. Not listed: restart `claude` and approve project servers. `npx` errors: `npx -y @upstash/context7-mcp --help` to warm the cache; check Node >= 20. apify "needs auth": `/mcp`, then sign in. |
| Grok 429 / rate limited | Back off and retry with jitter. Switch to a cheaper/faster model via `GROK_MODEL`. Use a teammate's key for the demo machine only. |
| Grok 401/403 | Key missing/expired or no credits. Check doctor's `env: XAI_API_KEY` row (shows set/missing only). |
| Model not found | IDs change. Run doctor (lists models the key can use) and set `GROK_MODEL`. |
| Voice WebSocket fails, text works | Venue network blocks WSS: **test on the phone hotspot**. Also try `XAI_API_HOST=api.grok.com`. |
| gRPC (xai-sdk) blocked but HTTPS works | Use `openai` client with `base_url="https://api.x.ai/v1"` for the demo. |
| Agent says "Blocked by guard.py" | Working as intended (secret or destructive op). Run the command yourself if it's truly safe. |
| Commit blocked by gitleaks | Remove the secret. If it's a false positive, add it to `.gitleaksignore` (the fingerprint gitleaks prints). |
| Merge conflict between agents | Stop both agents, resolve by hand, commit. Re-split folders. |
