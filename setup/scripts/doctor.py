"""Hackathon smoke test. Run: uv run python scripts/doctor.py [--offline]

--offline: no API calls and no external CLIs; only structure, JSON/TOML parsing, guard tests (used in CI).

Prints a PASS/FAIL table. Never prints secret values (only "set"/"missing").
Never crashes on missing keys: those checks report FAIL/SKIP and the run continues.
Exit code: 0 if no FAIL, else 1.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- config ---
# Model IDs change fast. Resolved from docs.x.ai (-> docs.grok.com) on 2026-12-18.
# Override with GROK_MODEL / GROK_VOICE_MODEL / XAI_API_HOST in .env.
GROK_MODELS = ["grok-4.7", "grok-4.3", "grok-4.20-0309-non-reasoning"]
GROK_VOICE_MODEL = "grok-voice-latest"
XAI_HOSTS = ["api.x.ai", "api.grok.com"]  # SDK default first; docs also show api.grok.com
TEXT_TIMEOUT_S = 20
VOICE_TIMEOUT_S = 15
REQUIRED_KEYS = ["XAI_API_KEY"]
OPTIONAL_KEYS = ["APIFY_TOKEN", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST", "MAZED_API_KEY"]
MCP_SERVERS = ["context7", "playwright", "apify"]
# --------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]
RESULTS: list[tuple[str, str, str]] = []
_SECRETS: list[str] = []


def scrub(text: str) -> str:
    """Remove any secret values (and bearer tokens) from a message before printing."""
    text = str(text)
    for s in _SECRETS:
        if s and len(s) >= 6:
            text = text.replace(s, "***")
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1***", text)
    text = re.sub(r"\bxai-[A-Za-z0-9]{8,}", "xai-***", text)
    text = re.sub(r"\bapify_api_[A-Za-z0-9]{8,}", "apify_api_***", text)
    return text.replace("\n", " ")[:110]


def record(name: str, status: str, detail: str = "") -> None:
    RESULTS.append((name, status, scrub(detail)))


def run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT)


def check(name: str):
    """Decorator: any exception becomes a FAIL row instead of a crash."""
    def deco(fn):
        def wrapper(*a, **kw):
            try:
                return fn(*a, **kw)
            except Exception as exc:  # noqa: BLE001
                record(name, "FAIL", f"{type(exc).__name__}: {exc}")
        return wrapper
    return deco


def _ver_tuple(s: str) -> tuple[int, ...]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", s)
    return tuple(int(x) for x in m.groups(default="0")) if m else (0,)


# ------------------------------------------------------------------ checks ---
def check_tools() -> None:
    specs = [  # name, argv, minimum version or None, required?
        ("git", ["git", "--version"], None, True),
        ("node", ["node", "--version"], (20, 0, 0), True),
        ("npm", ["npm", "--version"], None, True),
        ("npx", ["npx", "--version"], None, True),
        ("uv", ["uv", "--version"], None, True),
        ("gitleaks", ["gitleaks", "version"], None, True),
        ("claude", ["claude", "--version"], None, True),
        ("bun", ["bun", "--version"], None, False),
    ]
    for name, argv, minimum, required in specs:
        if not shutil.which(argv[0]):
            record(f"tool: {name}", "FAIL" if required else "INFO", "not installed")
            continue
        try:
            out = run(argv, timeout=20).stdout.strip().splitlines()[0]
        except Exception as exc:  # noqa: BLE001
            record(f"tool: {name}", "FAIL", str(exc))
            continue
        if minimum and _ver_tuple(out) < minimum:
            record(f"tool: {name}", "FAIL", f"{out} (need >= {'.'.join(map(str, minimum))})")
        else:
            record(f"tool: {name}", "PASS", out)
    py = sys.version.split()[0]
    record("tool: python (venv)", "PASS" if sys.version_info >= (3, 10) else "FAIL", py)


def check_env() -> dict[str, str]:
    env_path = ROOT / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        record(".env", "FAIL", "python-dotenv missing: run `uv sync`")
        return {}
    if not env_path.exists():
        record(".env exists", "FAIL", "missing: cp .env.example .env and fill it in")
    else:
        record(".env exists", "PASS", "found")
        load_dotenv(env_path, override=False)
    values = {}
    for key in REQUIRED_KEYS + OPTIONAL_KEYS:
        val = (os.getenv(key) or "").strip()
        values[key] = val
        if val:
            _SECRETS.append(val)
        status = "PASS" if val else ("FAIL" if key in REQUIRED_KEYS else "WARN")
        record(f"env: {key}", status, "set" if val else "missing")
    return values


def _hosts() -> list[str]:
    override = (os.getenv("XAI_API_HOST") or "").strip()
    return [override] if override else XAI_HOSTS


def _models() -> list[str]:
    override = (os.getenv("GROK_MODEL") or "").strip()
    return [override] + [m for m in GROK_MODELS if m != override] if override else GROK_MODELS


@check("grok: key + models (REST)")
def check_grok_rest(key: str) -> str | None:
    """Validate the key with GET /v1/models; return the first preferred model the key can use."""
    import httpx

    if not key:
        record("grok: key + models (REST)", "FAIL", "XAI_API_KEY missing")
        return None
    last = ""
    for host in _hosts():
        try:
            r = httpx.get(f"https://{host}/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=TEXT_TIMEOUT_S)
        except httpx.HTTPError as exc:
            last = f"{host}: {type(exc).__name__}"
            continue
        if r.status_code != 200:
            last = f"{host}: HTTP {r.status_code}"
            continue
        ids = [m.get("id", "") for m in r.json().get("data", [])]
        pick = next((m for m in _models() if m in ids), None)
        record("grok: key + models (REST)", "PASS", f"{host}: {len(ids)} models; using {pick or _models()[0] + ' (not listed)'}")
        return pick
    record("grok: key + models (REST)", "FAIL", last)
    return None


@check("grok: text call (xai-sdk)")
def check_grok_text(key: str, preferred: str | None) -> None:
    if not key:
        record("grok: text call (xai-sdk)", "FAIL", "XAI_API_KEY missing")
        return
    from xai_sdk import Client
    from xai_sdk.chat import user

    models = ([preferred] if preferred else []) + [m for m in _models() if m != preferred]
    errors = []
    for host in _hosts():
        client = Client(api_key=key, api_host=host, timeout=TEXT_TIMEOUT_S)
        for model in models:
            t0 = time.monotonic()
            try:
                chat = client.chat.create(model=model, max_tokens=5)
                chat.append(user("Reply with the single word: pong"))
                content = (chat.sample().content or "").strip()
                record("grok: text call (xai-sdk)", "PASS", f"{host} {model} -> {content[:20]!r} in {time.monotonic() - t0:.1f}s")
                return
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{host}/{model}: {type(exc).__name__} {str(exc)[:60]}")
                if "UNAUTHENTICATED" in str(exc) or "PERMISSION_DENIED" in str(exc):
                    break  # wrong key/credits: other models won't help
    record("grok: text call (xai-sdk)", "FAIL", errors[-1] if errors else "no attempts")


@check("grok: realtime voice (WS)")
def check_grok_voice(key: str) -> None:
    if not key:
        record("grok: realtime voice (WS)", "FAIL", "XAI_API_KEY missing")
        return
    from websockets.asyncio.client import connect

    model = (os.getenv("GROK_VOICE_MODEL") or GROK_VOICE_MODEL).strip()

    async def probe(host: str) -> tuple[str, str]:
        url = f"wss://{host}/v1/realtime?model={model}"
        seen: list[str] = []
        async with connect(url, additional_headers={"Authorization": f"Bearer {key}"},
                           open_timeout=VOICE_TIMEOUT_S, close_timeout=5) as ws:
            await ws.send(json.dumps({"type": "session.update", "session": {
                "voice": "eve", "instructions": "Smoke test.", "turn_detection": {"type": "server_vad"}}}))
            deadline = time.monotonic() + VOICE_TIMEOUT_S
            while time.monotonic() < deadline:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=max(0.1, deadline - time.monotonic()))
                except asyncio.TimeoutError:
                    break
                if isinstance(msg, bytes):
                    continue
                ev = json.loads(msg).get("type", "?")
                seen.append(ev)
                if ev == "error":
                    return "FAIL", f"{host}: server error event after {seen}"
                if ev == "session.updated":
                    break
            # leaving the context manager closes the socket cleanly
        if not seen:
            return "FAIL", f"{host}: connected but no server event in {VOICE_TIMEOUT_S}s"
        status = "PASS" if "session.updated" in seen else "WARN"
        return status, f"{host} {model}: events {seen[:4]}"

    last = ("FAIL", "no attempts")
    for host in _hosts():
        try:
            last = asyncio.run(probe(host))
        except Exception as exc:  # noqa: BLE001
            last = ("FAIL", f"{host}: {type(exc).__name__} {exc}")
        if last[0] != "FAIL":
            break
    record("grok: realtime voice (WS)", *last)


@check("apify: token")
def check_apify(token: str) -> None:
    import httpx

    if not token:
        record("apify: token", "SKIP", "APIFY_TOKEN not set")
        return
    r = httpx.get("https://api.apify.com/v2/users/me", headers={"Authorization": f"Bearer {token}"}, timeout=15)
    record("apify: token", "PASS" if r.status_code == 200 else "FAIL", f"HTTP {r.status_code}")


@check("claude: project MCP servers")
def check_mcp() -> None:
    if not shutil.which("claude"):
        record("claude: project MCP servers", "FAIL", "claude CLI not found")
        return
    out = run(["claude", "mcp", "list"], timeout=120).stdout
    for name in MCP_SERVERS:
        line = next((l for l in out.splitlines() if l.startswith(f"{name}:")), "")
        if "Connected" in line:
            record(f"mcp: {name}", "PASS", "connected")
        elif "authentication" in line.lower():
            record(f"mcp: {name}", "WARN", "needs auth: run /mcp in Claude Code")
        elif "pending approval" in line.lower():
            record(f"mcp: {name}", "WARN", "pending approval: start `claude` here and approve the project servers")
        elif line:
            record(f"mcp: {name}", "FAIL", line.split(" - ")[-1])
        else:
            record(f"mcp: {name}", "FAIL", "not listed: approve .mcp.json servers on first `claude` launch")


@check("guard hook tests")
def check_guard() -> None:
    r = run([sys.executable, "-m", "pytest", "-q", "tests/test_guard.py"], timeout=120)
    tail = (r.stdout.strip().splitlines() or ["no output"])[-1]
    record("guard hook tests", "PASS" if r.returncode == 0 else "FAIL", tail)


@check("git: pre-commit gitleaks")
def check_precommit() -> None:
    hooks_path = run(["git", "config", "core.hooksPath"]).stdout.strip()
    prefix = run(["git", "rev-parse", "--show-prefix"]).stdout.strip()
    ok = hooks_path == f"{prefix}scripts/git-hooks" and os.access(ROOT / "scripts/git-hooks/pre-commit", os.X_OK)
    record("git: pre-commit gitleaks", "PASS" if ok and shutil.which("gitleaks") else "FAIL",
           f"core.hooksPath={hooks_path or 'unset'}")


@check("grok build: CLI")
def check_grok_cli() -> None:
    """xAI Grok Build prints `grok X.Y.Z (<commit>)`; superagent-ai/grok-cli is an unrelated npm tool."""
    paths = []
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(d) / "grok"
        if p.is_file() and os.access(p, os.X_OK) and str(p.resolve()) not in {str(Path(x).resolve()) for x in paths}:
            paths.append(str(p))
    if not paths:
        record("grok build: CLI", "FAIL", "not installed: see RUNBOOK.md (Grok Build)")
        return
    out = run(["grok", "--version"], timeout=20).stdout.strip()
    target = str(Path(paths[0]).resolve())
    is_xai = bool(re.match(r"^grok \d+\.\d+\.\d+", out)) and ".grok" in target
    if not is_xai:
        record("grok build: CLI", "FAIL", f"`grok` on PATH is not xAI Grok Build ({out or target}); superagent grok-cli?")
    else:
        pinned = _pinned_grok_version()
        ver = out.split()[1]
        note = "" if not pinned or pinned == ver else f" (VERSIONS.md pins {pinned})"
        record("grok build: CLI", "WARN" if note else "PASS", out + note)
    if len(paths) > 1:
        record("grok build: PATH", "WARN", f"{len(paths)} grok binaries: {', '.join(paths)}")


def _pinned_grok_version() -> str | None:
    f = ROOT / "VERSIONS.md"
    m = re.search(r"GROK_BUILD_VERSION=(\d+\.\d+\.\d+)", f.read_text()) if f.exists() else None
    return m.group(1) if m else None


def check_grok_keys() -> None:
    for key in ("XAI_API_KEY", "GROK_CODE_XAI_API_KEY"):
        val = (os.getenv(key) or "").strip()
        if val:
            _SECRETS.append(val)
        record(f"grok build: {key}", "INFO", "set" if val else "missing (fine if signed in via browser)")


@check("config files")
def check_configs() -> None:
    """Structure + parse checks only. Safe offline and in CI."""
    import tomllib

    required = [".gitignore", ".env.example", "pyproject.toml", "uv.lock", ".mcp.json", ".claude/settings.json",
                ".claude/hooks/guard.py", ".grok/config.toml", "CLAUDE.md", "scripts/git-hooks/pre-commit"]
    missing = [f for f in required if not (ROOT / f).exists()]
    record("structure: required files", "FAIL" if missing else "PASS", f"missing {missing}" if missing else f"{len(required)} present")

    not_exec = [str(p.relative_to(ROOT)) for p in [*ROOT.glob("*.sh"), *(ROOT / "scripts").glob("*.sh"),
                ROOT / "scripts/git-hooks/pre-commit", ROOT / ".claude/hooks/guard.py"] if p.exists() and not os.access(p, os.X_OK)]
    record("structure: executable bits", "FAIL" if not_exec else "PASS", f"not executable: {not_exec}" if not_exec else "ok")

    parsed: dict[str, object] = {}
    for rel in (".mcp.json", ".claude/settings.json"):
        try:
            parsed[rel] = json.loads((ROOT / rel).read_text())
            record(f"json: {rel}", "PASS", "valid")
        except Exception as exc:  # noqa: BLE001
            record(f"json: {rel}", "FAIL", f"{type(exc).__name__}: {exc}")
    for rel in (".grok/config.toml", "pyproject.toml"):
        try:
            parsed[rel] = tomllib.loads((ROOT / rel).read_text())
            record(f"toml: {rel}", "PASS", "valid")
        except Exception as exc:  # noqa: BLE001
            record(f"toml: {rel}", "FAIL", f"{type(exc).__name__}: {exc}")

    grok = parsed.get(".grok/config.toml")
    if isinstance(grok, dict):
        extra = sorted(set(grok) - {"permission", "mcp_servers", "plugins"})
        record("grok config: sections", "FAIL" if extra else "PASS",
               f"project file ignores {extra}" if extra else f"{sorted(grok)}")
    mcp = parsed.get(".mcp.json")
    if isinstance(mcp, dict) and isinstance(grok, dict):
        a, b = set(mcp.get("mcpServers", {})), set(grok.get("mcp_servers", {}))
        record("mcp: names match (claude/grok)", "PASS" if a == b == set(MCP_SERVERS) else "FAIL",
               f"claude={sorted(a)} grok={sorted(b)}")
    settings = parsed.get(".claude/settings.json")
    if isinstance(settings, dict):
        pre = settings.get("hooks", {}).get("PreToolUse", [])
        ok = len(pre) == 1 and "guard.py" in json.dumps(pre) and \
            settings.get("permissions", {}).get("disableBypassPermissionsMode") == "disable"
        record("claude settings: guard + no bypass", "PASS" if ok else "FAIL", f"{len(pre)} PreToolUse hook(s)")


# -------------------------------------------------------------------- main ---
def main() -> int:
    offline = "--offline" in sys.argv[1:]
    print("Hackathon doctor — no secret values are ever printed." + ("  [--offline: no network, no CLIs]" if offline else "") + "\n")
    if offline:
        record("tool: python (venv)", "PASS" if sys.version_info >= (3, 10) else "FAIL", sys.version.split()[0])
        check_configs()
        check_guard()
    else:
        check_tools()
        env = check_env()
        key = env.get("XAI_API_KEY", "")
        preferred = check_grok_rest(key)
        check_grok_text(key, preferred)
        check_grok_voice(key)
        check_apify(env.get("APIFY_TOKEN", ""))
        check_mcp()
        check_grok_cli()
        check_grok_keys()
        check_configs()
        check_guard()
        check_precommit()

    w = max(len(n) for n, _, _ in RESULTS)
    print(f"{'CHECK'.ljust(w)}  STATUS  DETAIL")
    print("-" * (w + 60))
    for name, status, detail in RESULTS:
        print(f"{name.ljust(w)}  {status:<6}  {detail}")
    fails = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    print(f"\n{len(RESULTS)} checks, {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
