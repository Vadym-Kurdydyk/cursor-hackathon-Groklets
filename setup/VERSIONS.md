# Pinned versions

Recorded on the kit author's machine (Ubuntu 26.04, x86_64) on 2026-12-18.
`bootstrap.sh` reads the `KEY=value` lines below. Edit them here, nowhere else.

| Tool | Version | How it's pinned |
|---|---|---|
| Python (project venv) | 3.11.18 | `.python-version` + `requires-python = ">=3.11,<3.12"`; uv downloads it |
| Python (system, info only) | 3.14.10 | not used by the project |
| Python deps | see `uv.lock` | `uv sync --frozen` installs exactly the lockfile |
| uv | 0.14.0 | `UV_VERSION=0.14.0` (installer: `https://astral.sh/uv/0.14.0/install.sh`) |
| Node.js | 26.15.0 | minimum 20 is enforced; any LTS >= 20 works |
| Claude Code | 2.1.352 | `CLAUDE_CODE_VERSION=2.1.352` (installer: `curl -fsSL https://claude.ai/install.sh \| bash -s 2.1.352`) |
| Grok Build | 2.0.21 | `GROK_BUILD_VERSION=2.0.21` (installer: `curl -fsSL https://x.ai/cli/unified/install.sh \| bash -s 2.0.21`) |
| gitleaks | 8.30.1 | `GITLEAKS_VERSION=8.30.1` (GitHub release, sha256 verified) |
| shellcheck | 0.12.0 | dev dependency `shellcheck-py==0.12.0.1` (in `.venv`, no global install) |

Notes
- `grok --version` on the author's machine: `grok 2.0.21 (87734434fd21, public 1.0.112) [unified]`.
- **Grok Build** is pinned with the documented installer's version argument. The npm package
  `@xai-official/grok` exists but is on a different release line (1.0.x) and isn't mentioned in the docs,
  so the kit doesn't use it. Grok Build updates itself automatically: set `GROK_DISABLE_AUTOUPDATER=1`
  to stay on the pinned version, or run `grok update --version 2.0.21` to go back to it.
- **Claude Code** also updates itself automatically. The pin is used only for fresh installs.
