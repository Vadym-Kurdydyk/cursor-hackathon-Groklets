#!/usr/bin/env python3
"""PreToolUse guard: second safety layer behind permissions.deny.

Permission rules only see the tool call Claude makes; this hook also inspects
whole Bash pipelines and nested `sh -c` strings. Stdlib only, cross-platform.

Exit 0 = allow, exit 2 = block (stderr is shown to Claude).
Fails OPEN on malformed input, logging to guard.log next to this file.
The log never contains command text or file contents, only tool name + reason.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shlex
import sys

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard.log")

# Variable names treated as secrets when echoed/printed.
SECRET_VAR = r"[A-Za-z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|PRIVATE_KEY)[A-Za-z0-9_]*"
SECRET_REF = re.compile(r"\$\{?" + SECRET_VAR + r"\}?")

# `.env` or `.env.<suffix>` as a path component; `.env.example` is allowed.
_ENV_FILE = re.compile(r"(?:^|[\s/\\'\"=<>|;&(:*,`])\.env(\.[A-Za-z0-9_.-]+)?(?=$|[\s'\"|;&)<>:,*`/\\])")
ALLOWED_ENV_SUFFIXES = {".example"}

_SSH = re.compile(r"(?:^|[\s/\\'\"=:~])\.ssh(?:$|[/\\\s'\"])")
_AWS = re.compile(r"(?:^|[\s/\\'\"=:~])\.aws(?:$|[/\\\s'\"])")
_KEY_FILE = re.compile(
    r"(?:\.pem|\.p12|\.pfx|(?:^|[/\\\s'\"])id_(?:rsa|dsa|ecdsa|ed25519)(?:\.pub)?)(?=$|[\s'\"|;&)<>,])",
    re.IGNORECASE,
)
_KEY_PATH_ONLY = re.compile(r"\.key$", re.IGNORECASE)  # only for file-path tools

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
PRINTERS = {"echo", "printf", "print", "cat", "tee", "printenv", "write-host", "write-output"}
PREFIXES = {"sudo", "command", "builtin", "exec", "nohup", "time", "xargs", "doas"}


def log(msg: str) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(f"{_dt.datetime.now().isoformat(timespec='seconds')} {msg}\n")
    except OSError:
        pass


def env_file_hit(text: str) -> bool:
    for m in _ENV_FILE.finditer(text):
        if (m.group(1) or "") not in ALLOWED_ENV_SUFFIXES:
            return True
    return False


def sensitive_path_reason(text: str, is_path: bool = False) -> str | None:
    if not text:
        return None
    if env_file_hit(text):
        return "references a .env file (only .env.example is allowed)"
    if _SSH.search(text):
        return "references ~/.ssh"
    if _AWS.search(text):
        return "references ~/.aws credentials"
    if _KEY_FILE.search(text) or (is_path and _KEY_PATH_ONLY.search(text.strip())):
        return "references a private key file"
    return None


def split_segments(cmd: str) -> list[str]:
    """Split on ; && || | & and newlines (quote-unaware but conservative)."""
    return [s.strip() for s in re.split(r"\|\||&&|[;|&\n]", cmd) if s.strip()]


def tokens(segment: str) -> list[str]:
    try:
        toks = shlex.split(segment, posix=True)
    except ValueError:
        toks = segment.split()
    # drop leading VAR=value assignments and wrapper commands
    while toks and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]) or toks[0] in PREFIXES):
        toks = toks[1:]
    return toks


def _base(tok: str) -> str:
    return re.split(r"[/\\]", tok)[-1].lower()


def rm_reason(toks: list[str]) -> str | None:
    if not toks or _base(toks[0]) not in {"rm", "rm.exe"}:
        return None
    flags = [t for t in toks[1:] if t.startswith("-")]
    targets = [t for t in toks[1:] if not t.startswith("-")]
    if "--no-preserve-root" in flags:
        return "rm --no-preserve-root"
    short = "".join(f[1:] for f in flags if not f.startswith("--"))
    recursive = "r" in short.lower() or "--recursive" in flags
    force = "f" in short or "--force" in flags
    if not (recursive and force):
        return None
    home = os.path.expanduser("~").replace("\\", "/").rstrip("/")
    for t in targets:
        n = t.replace("\\", "/").rstrip("/") or "/"
        parts = [p for p in n.split("/") if p]
        if n in {"/", "/*", "*", ".", "./*", "~", "~/*", "$HOME", "${HOME}", "$HOME/*", "${HOME}/*", home, home + "/*"}:
            return f"rm -rf on a root/home/wildcard target ({t})"
        if ".." in parts:
            return f"rm -rf with a parent-directory (..) target ({t})"
        if n.startswith("/") and len(parts) <= 1:
            return f"rm -rf on a top-level system directory ({t})"
        if n.startswith(("~/", "$HOME/", "${HOME}/")) and len(parts) <= 2:
            return f"rm -rf on a top-level home directory ({t})"
    return None


def push_reason(toks: list[str]) -> str | None:
    low = [t.lower() for t in toks]
    if not low or _base(low[0]) not in {"git", "git.exe"} or "push" not in low:
        return None
    after = toks[low.index("push") + 1:]
    for t in after:
        if t in {"-f", "--force", "--force-with-lease", "--force-if-includes"} or t.startswith("--force"):
            return "force push"
        if re.match(r"^-[a-zA-Z]*f[a-zA-Z]*$", t):
            return "force push (-f)"
        if t.startswith("+") and len(t) > 1:
            return "force push (+refspec)"
    return None


def secret_print_reason(segment: str, toks: list[str]) -> str | None:
    name = _base(toks[0]) if toks else ""
    if name in {"printenv", "env"} and (len(toks) == 1 or name == "printenv"):
        return "dumps environment variables"
    if name == "set" and len(toks) == 1:
        return "dumps shell variables"
    if name in {"export", "declare", "typeset"} and any(t in {"-p", "-x", "-px"} for t in toks[1:]):
        return "dumps exported variables"
    if name in {"export", "declare", "typeset"} and len(toks) == 1:
        return "dumps exported variables"
    if name in PRINTERS and SECRET_REF.search(segment):
        return "echoes a secret environment variable"
    if re.search(r"\b(?:print|pprint|echo|console\.log|logging\.\w+|logger\.\w+)\s*\(?[^\n]*\b(?:os\.environ|os\.getenv|getenv|process\.env)\b", segment):
        return "prints environment variables from code"
    if re.search(r"\bprint\s*\(\s*(?:dict\s*\()?\s*os\.environ\b", segment):
        return "prints os.environ"
    return None


def bash_reason(cmd: str, depth: int = 0) -> str | None:
    if depth > 3:
        return None
    r = sensitive_path_reason(cmd)
    if r:
        return r
    # Whole-pipeline check: download piped into a shell.
    if re.search(r"\b(?:curl|wget|iwr|invoke-webrequest)\b[^\n]*\|\s*(?:sudo\s+)?(?:\w+/)*(?:sh|bash|zsh|dash|python3?|iex)\b", cmd, re.IGNORECASE):
        return "download piped into a shell"
    for seg in split_segments(cmd):
        toks = tokens(seg)
        if not toks:
            continue
        for check in (rm_reason, push_reason):
            r = check(toks)
            if r:
                return r
        r = secret_print_reason(seg, toks)
        if r:
            return r
        # Recurse into `sh -c "..."` / `bash -lc "..."` / `eval "..."`.
        if _base(toks[0]) in SHELLS or toks[0] == "eval":
            for i, t in enumerate(toks[1:], start=1):
                if (toks[0] == "eval" or re.match(r"^-[a-z]*c[a-z]*$", t)) and i + (0 if toks[0] == "eval" else 1) < len(toks):
                    inner = toks[i] if toks[0] == "eval" else toks[i + 1]
                    r = bash_reason(inner, depth + 1)
                    if r:
                        return r
                    break
    return None


# Claude Code names + Grok Build names (it runs .claude/settings.json hooks too, see ~/.grok/docs 10-hooks.md).
SHELL_TOOLS = {"bash", "run_terminal_command", "shell", "run_command", "powershell"}
PATH_KEYS = ("file_path", "notebook_path", "path", "target_file", "target_notebook", "file", "filename")


def evaluate(payload: dict) -> str | None:
    tool = str(payload.get("tool_name") or payload.get("toolName") or "")
    ti = payload.get("tool_input") or payload.get("toolInput") or {}
    if not isinstance(ti, dict):
        raise ValueError("tool_input is not an object")
    if tool.lower() in SHELL_TOOLS:
        return bash_reason(str(ti.get("command") or ""))
    # Any other tool (Read/Edit/Write/Grep, read_file/search_replace/grep/list_dir, StrReplace...):
    # check every path-like field, plus a search glob.
    for key in PATH_KEYS:
        val = ti.get(key)
        if isinstance(val, str):
            r = sensitive_path_reason(val, is_path=True)
            if r:
                return r
    glob = ti.get("glob")
    if isinstance(glob, str):
        return sensitive_path_reason(glob)
    return None


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("payload is not an object")
        reason = evaluate(payload)
    except Exception as exc:  # fail open, but leave a trace
        log(f"FAIL-OPEN malformed input: {type(exc).__name__}: {exc}")
        return 0
    if reason:
        log(f"BLOCK tool={payload.get('tool_name')} reason={reason}")
        sys.stderr.write(
            f"[guard.py] Blocked {payload.get('tool_name')}: {reason}. "
            "Secrets stay in .env (load with load_dotenv + os.getenv, never print them). "
            "If this is a false positive, ask the user to run it themselves.\n"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
