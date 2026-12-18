#!/usr/bin/env bash
# One-command setup for a teammate: ./bootstrap.sh
# Idempotent (safe to re-run). Never uses sudo. Never prints secret values.
#
#   --dry-run            print every action, change nothing
#   --yes                answer "yes" to install prompts (default in non-interactive shells: "no")
#   --skip-global        never offer to install CLIs (uv, claude, grok, gitleaks)
#   --apply-user-config  back up ~/.grok/config.toml, then add the recommended [sandbox] profile
#   --no-doctor          skip the final scripts/doctor.py run
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

DRY_RUN=0 ASSUME_YES=0 SKIP_GLOBAL=0 APPLY_USER_CONFIG=0 RUN_DOCTOR=1
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    --skip-global) SKIP_GLOBAL=1 ;;
    --apply-user-config) APPLY_USER_CONFIG=1 ;;
    --no-doctor) RUN_DOCTOR=0 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

# ---------------------------------------------------------------- helpers ---
c_ok=$'\033[32m' c_warn=$'\033[33m' c_err=$'\033[31m' c_off=$'\033[0m'
[ -t 1 ] || { c_ok=""; c_warn=""; c_err=""; c_off=""; }
step() { printf '\n== %s\n' "$*"; }
ok()   { printf '%s  ok%s  %s\n' "$c_ok" "$c_off" "$*"; }
warn() { printf '%s  !!%s  %s\n' "$c_warn" "$c_off" "$*"; }
die()  { printf '%s  FAIL%s %s\n' "$c_err" "$c_off" "$*" >&2; exit 1; }
run()  { if [ "$DRY_RUN" = 1 ]; then printf '  [dry-run] %s\n' "$*"; else "$@"; fi; }

ask() {  # ask "question" -> 0 for yes
  if [ "$DRY_RUN" = 1 ]; then printf '  [dry-run] would ask: %s [y/N]\n' "$1"; return 1; fi
  if [ "$ASSUME_YES" = 1 ]; then printf '  %s [y/N] y (--yes)\n' "$1"; return 0; fi
  if [ ! -t 0 ]; then printf '  %s [y/N] n (non-interactive)\n' "$1"; return 1; fi
  local reply; read -r -p "  $1 [y/N] " reply; [[ "$reply" =~ ^[Yy]$ ]]
}

pinned() { sed -n "s/^.*$1=\\([0-9][0-9.]*\\).*$/\\1/p" VERSIONS.md | head -n1; }
ver_ge() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n1)" = "$2" ]; }

# Download an installer to a temp file, then run it (never pipe curl into a shell).
run_installer() {  # run_installer <url> [args...]
  local url="$1"; shift
  if [ "$DRY_RUN" = 1 ]; then printf '  [dry-run] download %s, then: bash <file> %s\n' "$url" "$*"; return 0; fi
  local tmp; tmp="$(mktemp)"
  curl -fsSL "$url" -o "$tmp" || { rm -f "$tmp"; die "download failed: $url"; }
  local rc=0
  bash "$tmp" "$@" || rc=$?
  rm -f "$tmp"
  [ "$rc" = 0 ] || die "installer failed ($url, exit $rc)"
}

export PATH="$HOME/.local/bin:$PATH"

UV_VERSION="$(pinned UV_VERSION)"
GROK_VERSION="$(pinned GROK_BUILD_VERSION)"
CLAUDE_VERSION="$(pinned CLAUDE_CODE_VERSION)"
GITLEAKS_VERSION="$(pinned GITLEAKS_VERSION)"

# --------------------------------------------------------------------- OS ---
step "Platform"
case "$(uname -s)" in
  Linux)
    if grep -qi microsoft /proc/version 2>/dev/null; then ok "Linux (WSL)"; else ok "Linux"; fi
    OS=linux ;;
  Darwin) ok "macOS"; OS=macos ;;
  MINGW*|MSYS*|CYGWIN*)
    die "Native Windows shell detected. Install WSL (wsl --install), open Ubuntu, clone the repo there, and re-run ./bootstrap.sh." ;;
  *) die "Unsupported OS: $(uname -s)" ;;
esac
case "$(uname -m)" in
  x86_64|amd64) ARCH=x64 ;;
  arm64|aarch64) ARCH=arm64 ;;
  *) ARCH="$(uname -m)" ;;
esac
[ "$DRY_RUN" = 1 ] && warn "dry run: nothing will be changed"

# --------------------------------------------------------- prerequisites ---
step "Prerequisites"
command -v git >/dev/null || die "git missing: install it with your package manager"
ok "git $(git --version | awk '{print $3}')"

command -v node >/dev/null || die "node missing: install Node.js LTS >= 20 (https://nodejs.org or nvm)"
NODE_V="$(node --version | tr -d v)"
ver_ge "$NODE_V" 20.0.0 || die "node $NODE_V is too old: need >= 20"
ok "node $NODE_V"

PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || die "python3 missing: install Python >= 3.10"
PY_V="$("$PY" -c 'import sys;print("%d.%d.%d"%sys.version_info[:3])')"
ver_ge "$PY_V" 3.10.0 || die "python $PY_V is too old: need >= 3.10"
ok "python $PY_V (uv will use a managed 3.11 for the project)"

if command -v uv >/dev/null; then
  ok "uv $(uv --version | awk '{print $2}')$( [ "$(uv --version | awk '{print $2}')" = "$UV_VERSION" ] || echo " (kit pins $UV_VERSION; fine)")"
elif [ "$SKIP_GLOBAL" = 1 ]; then
  die "uv missing (and --skip-global): https://docs.astral.sh/uv/getting-started/installation/"
elif ask "uv is missing. Install uv $UV_VERSION into ~/.local/bin (official installer, no sudo)?"; then
  run_installer "https://astral.sh/uv/$UV_VERSION/install.sh"
  [ "$DRY_RUN" = 1 ] || command -v uv >/dev/null || die "uv install failed"
else
  die "uv is required. Install: https://docs.astral.sh/uv/getting-started/installation/"
fi

# ------------------------------------------------------------ agent CLIs ---
step "Agent CLIs"
if command -v claude >/dev/null; then
  ok "claude $(claude --version 2>/dev/null | awk '{print $1}')"
else
  warn "Claude Code missing. Official install: curl -fsSL https://claude.ai/install.sh | bash -s $CLAUDE_VERSION"
  if [ "$SKIP_GLOBAL" = 0 ] && ask "Install Claude Code $CLAUDE_VERSION now (no sudo)?"; then
    run_installer "https://claude.ai/install.sh" "$CLAUDE_VERSION"
  fi
fi

grok_kind() {  # prints xai | other | none
  command -v grok >/dev/null || { echo none; return; }
  local out target
  out="$(grok --version 2>/dev/null | head -n1 || true)"
  target="$(readlink -f "$(command -v grok)" 2>/dev/null || command -v grok)"
  if [[ "$out" =~ ^grok\ [0-9]+\.[0-9]+\.[0-9]+ ]] && [[ "$target" == *"/.grok/"* ]]; then echo xai; else echo other; fi
}
GROK_INSTALL_CMD="curl -fsSL https://x.ai/cli/unified/install.sh | bash -s $GROK_VERSION"
case "$(grok_kind)" in
  xai)
    GV="$(grok --version | awk '{print $2}')"
    if [ "$GV" = "$GROK_VERSION" ]; then ok "grok $GV (xAI Grok Build, pinned)"
    else warn "grok $GV, kit pins $GROK_VERSION. To match: grok update --version $GROK_VERSION"; fi
    GROKS="$(type -ap grok 2>/dev/null | while read -r p; do readlink -f "$p" 2>/dev/null || echo "$p"; done | sort -u)"
    if [ "$(printf '%s\n' "$GROKS" | grep -c .)" -gt 1 ]; then warn "several different grok binaries on PATH:"; printf '%s\n' "$GROKS" | sed 's/^/      /'; fi
    ;;
  other)
    warn "The 'grok' on PATH is NOT xAI Grok Build ($(command -v grok)); likely superagent-ai/grok-cli (@vibe-kit/grok-cli)."
    warn "Not removing it. The xAI installer would replace that command: $GROK_INSTALL_CMD"
    ;;
  none)
    warn "Grok Build missing. Official install (no sudo): $GROK_INSTALL_CMD"
    warn "It installs to ~/.grok and links grok/agent/gork/agent-host (and cursor-agent if free) in ~/.local/bin."
    if [ "$SKIP_GLOBAL" = 0 ] && ask "Install Grok Build $GROK_VERSION now?"; then
      run_installer "https://x.ai/cli/unified/install.sh" "$GROK_VERSION"
      if [ "$DRY_RUN" = 0 ] && [ "$(grok --version 2>/dev/null | awk '{print $2}')" != "$GROK_VERSION" ]; then
        warn "Pinning did not take: grok reports '$(grok --version 2>/dev/null || echo none)', kit expects $GROK_VERSION"
      fi
    fi
    ;;
esac

if command -v gitleaks >/dev/null; then
  ok "gitleaks $(gitleaks version)"
else
  warn "gitleaks missing: the pre-commit hook will refuse commits until it is installed."
  case "$OS-$ARCH" in linux-x64|linux-arm64|macos-x64|macos-arm64) GL_OK=1 ;; *) GL_OK=0 ;; esac
  GL_OS=$([ "$OS" = macos ] && echo darwin || echo linux)
  GL_FILE="gitleaks_${GITLEAKS_VERSION}_${GL_OS}_${ARCH}.tar.gz"
  GL_URL="https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}"
  if [ "$SKIP_GLOBAL" = 0 ] && [ "$GL_OK" = 1 ] && ask "Install gitleaks $GITLEAKS_VERSION into ~/.local/bin (GitHub release, checksum verified)?"; then
    if [ "$DRY_RUN" = 1 ]; then
      printf '  [dry-run] download %s/%s, verify sha256, install to ~/.local/bin\n' "$GL_URL" "$GL_FILE"
    else
      tmpd="$(mktemp -d)"
      curl -fsSL -o "$tmpd/$GL_FILE" "$GL_URL/$GL_FILE"
      curl -fsSL -o "$tmpd/sums.txt" "$GL_URL/gitleaks_${GITLEAKS_VERSION}_checksums.txt"
      want="$(awk -v f="$GL_FILE" '$2==f{print $1}' "$tmpd/sums.txt")"
      got="$( (sha256sum "$tmpd/$GL_FILE" 2>/dev/null || shasum -a 256 "$tmpd/$GL_FILE") | awk '{print $1}')"
      [ -n "$want" ] && [ "$want" = "$got" ] || { rm -rf "$tmpd"; die "gitleaks checksum mismatch"; }
      tar -xzf "$tmpd/$GL_FILE" -C "$tmpd" gitleaks
      mkdir -p "$HOME/.local/bin" && install -m 755 "$tmpd/gitleaks" "$HOME/.local/bin/gitleaks"
      rm -rf "$tmpd"; ok "gitleaks $(gitleaks version)"
    fi
  else
    warn "Install manually: brew install gitleaks, or $GL_URL"
  fi
fi

# ------------------------------------------------------------ python env ---
step "Python environment"
if command -v uv >/dev/null; then
  run uv sync --frozen
  [ "$DRY_RUN" = 1 ] || ok "uv sync --frozen (.venv matches uv.lock)"
else
  warn "uv unavailable: skipped (dry run)"
fi

# ------------------------------------------------------------------ .env ---
step "Secrets file"
if [ -e .env ]; then
  ok ".env already exists: left untouched"
else
  run cp .env.example .env
  [ "$DRY_RUN" = 1 ] || chmod 600 .env
  if [ "$DRY_RUN" = 1 ]; then ok "would create .env from .env.example"; else ok "created .env from .env.example (empty values)"; fi
fi
warn "Fill .env with YOUR OWN keys (each teammate uses their own on-site Grok credits). Never commit or paste it."

# ------------------------------------------------------------- git hooks ---
step "Git hooks"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  hooks_rel="$(git rev-parse --show-prefix)scripts/git-hooks"   # kit may live in a subfolder (e.g. setup/)
  if [ "$(git config core.hooksPath || true)" = "$hooks_rel" ]; then ok "pre-commit gitleaks hook already active"
  else run git config core.hooksPath "$hooks_rel"
       [ "$DRY_RUN" = 1 ] || ok "pre-commit gitleaks hook enabled (core.hooksPath)"; fi
else
  warn "not a git repo yet: run 'git init' and re-run ./bootstrap.sh to enable the pre-commit hook"
fi

# ---------------------------------------------------- user-level configs ---
step "User-level agent config (not touched unless --apply-user-config)"
GROK_USER_CFG="${GROK_HOME:-$HOME/.grok}/config.toml"
SNIPPET='[sandbox]
profile = "workspace"   # writes limited to the workspace; see docs.x.ai/build/features/sandbox'
if [ "$APPLY_USER_CONFIG" = 1 ]; then
  if [ -f "$GROK_USER_CFG" ] && grep -q '^\[sandbox\]' "$GROK_USER_CFG"; then
    ok "$GROK_USER_CFG already has a [sandbox] section: left untouched"
  else
    if [ -f "$GROK_USER_CFG" ]; then
      BK="$GROK_USER_CFG.bak-$(date +%Y%m%d-%H%M%S)"
      run cp -p "$GROK_USER_CFG" "$BK"; ok "backup: $BK"
    else
      run mkdir -p "$(dirname "$GROK_USER_CFG")"
    fi
    if [ "$DRY_RUN" = 1 ]; then printf '  [dry-run] append [sandbox] profile = "workspace" to %s\n' "$GROK_USER_CFG"
    else printf '\n# added by hackathon-kit bootstrap.sh\n%s\n' "$SNIPPET" >> "$GROK_USER_CFG"; ok "added [sandbox] to $GROK_USER_CFG"; fi
  fi
else
  echo "  Recommended for $GROK_USER_CFG (add it yourself, or re-run with --apply-user-config):"
  printf '%s\n' "$SNIPPET" | sed 's/^/      /'
  echo "  ~/.claude is never modified by this kit; project rules live in .claude/settings.json."
fi

# ---------------------------------------------------------------- doctor ---
if [ "$RUN_DOCTOR" = 1 ]; then
  step "Doctor"
  if [ "$DRY_RUN" = 1 ]; then echo "  [dry-run] uv run python scripts/doctor.py"
  else uv run python scripts/doctor.py || warn "doctor reported FAILs (expected until .env has keys)"; fi
fi

step "Next steps"
cat <<'EOF'
  1. Put your own keys in the secrets file (.env), then: uv run python scripts/doctor.py
  2. Claude Code:  claude      -> approve the project MCP servers (context7, playwright, apify) when asked;
                                  run /mcp to sign in to apify
  3. Grok Build:   scripts/grok_worktree.sh <name>, then run the cd + grok line it prints
                                  -> sign in with the browser, or export XAI_API_KEY for API-key auth
                                  (--trust once per worktree: without it Grok skips the guard hook + CLAUDE.md)
  4. Read README.md (who edits which folder) and RUNBOOK.md (if X breaks).
EOF
