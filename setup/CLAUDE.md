# Grok Build Hackathon Vienna 2026 — project rules

## Hackathon mode
- Ship the demo path only. No tests except smoke tests (`scripts/doctor.py`, `tests/`).
- No premature abstractions: inline first, extract only on the third repeat.
- Small commits with clear messages. Commit before any risky change (refactor, dep bump, mass edit).
- Use plan mode before any multi-file change.
- One teammate per top-level folder to avoid merge conflicts; shared files (pyproject.toml, .mcp.json, CLAUDE.md) change only after telling the team.

## Stack
- Python 3.11 via uv (`uv add <pkg>`, `uv run <cmd>`; never `pip install`). Deps pinned in pyproject.toml.
- LLM: Grok via `xai-sdk` (gRPC, host api.x.ai) or `openai` with `base_url="https://api.x.ai/v1"`.
- Voice: Grok realtime WebSocket `wss://api.x.ai/v1/realtime?model=<voice model>`.
- Web/API: FastAPI + uvicorn; quick UI: Gradio. Optional: Apify (scraping), Mazed (voice/video agent calling our MCP tools), Langfuse (tracing).

## Layout
- `backend/`    FastAPI app, Grok calls
- `frontend/`   UI (Gradio or web)
- `mcp_server/` MCP tools exposed to Mazed / Claude
- `scripts/`    doctor.py (smoke test), new_project.sh, git-hooks/
- `tests/`      smoke tests only

## Secrets
- Only via `os.getenv(...)` after `load_dotenv()`. Never print, log, or hardcode keys; never commit them.
- Never read, cat, grep, or edit `.env` / `.env.*` (only `.env.example`). A PreToolUse hook (`.claude/hooks/guard.py`) blocks this.
- To check a key, report only "set" / "missing".
- Browser clients must use ephemeral tokens, never the raw XAI_API_KEY.

## Grok: don't trust memory
- Model IDs and SDK signatures change fast. Before writing Grok code, check the docs:
  context7 MCP, or fetch https://docs.x.ai/developers/quickstart.md (redirects to docs.grok.com).
- Do not hardcode model IDs in several places: one constant / env var (`GROK_MODEL`, `GROK_VOICE_MODEL`).
- Docs also show host `api.grok.com`; `api.x.ai` is the SDK default. Keep the host configurable (`XAI_API_HOST`).

## MCP servers (project scope, .mcp.json)
- context7 (library docs), playwright (browser), apify (scraping; OAuth via `/mcp`). Don't add more without asking.

## Agents (Claude Code + Grok Build both read this file)
- Only one agent edits a given top-level folder at a time. Claim it in chat before starting.
- Grok Build works in its own git worktree: `scripts/grok_worktree.sh <name>` creates
  `../<repo>-grok-<name>` on new branch `grok/<name>`. Never point two agents at the same checkout.
- Merge only through git (commit on your branch, then merge/PR into main). Never copy files between worktrees.
- Same safety rules for both: .claude/settings.json and .grok/config.toml mirror each other.

## Tooling
- No workflow plugins/skills are active in this project unless the user adds them explicitly.
- Never use --dangerously-skip-permissions; bypass mode is disabled in .claude/settings.json.
- Pre-commit runs gitleaks; if it blocks, remove the secret — never `--no-verify`.
