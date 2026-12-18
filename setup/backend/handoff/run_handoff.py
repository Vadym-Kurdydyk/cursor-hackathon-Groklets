"""CLI: write the technical spec for the dev team after a client call.

From setup/:
  uv run python -m backend.handoff.run_handoff --no-server --dry-run     # free: print what Grok would get
  uv run python -m backend.handoff.run_handoff                           # real call, server on :8000 for tasks
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from backend import handoff


def main() -> int:
    p = argparse.ArgumentParser(description="Mazed summary + tasks + diffs -> technical spec (Markdown)")
    p.add_argument("--summary", type=Path, default=handoff.FIXTURE, help="Mazed summary JSON (default: test fixture)")
    p.add_argument("--base-url", default="http://localhost:8000", help="War Room server, for GET /tasks")
    p.add_argument("--no-server", action="store_true", help="don't fetch tasks; use git diffs only")
    p.add_argument("--demo-repo", type=Path, default=handoff.DEMO_REPO)
    p.add_argument("--out", type=Path, default=handoff.OUT_DIR)
    p.add_argument("--dry-run", action="store_true", help="print the assembled input, no Grok call")
    a = p.parse_args()

    try:
        result = handoff.run(a.summary, None if a.no_server else a.base_url, a.demo_repo, a.out, a.dry_run)
    except handoff.MissingConfig as exc:
        print(f"Can't call Grok: {exc}", file=sys.stderr)
        return 1
    if a.dry_run:
        print(result)
        print(f"\n[dry run] {len(str(result)):,} chars would be sent to Grok", file=sys.stderr)
    else:
        print(f"Spec written: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
