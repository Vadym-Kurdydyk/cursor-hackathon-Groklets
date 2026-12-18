"""Acceptance check for the runner. Real Grok run: seed, start, revise, merge.

From setup/:  uv run python backend/runner/try_runner.py

DEMO_SEED is set before backend.runner is imported, because the runner reads it at import.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SETUP = Path(__file__).resolve().parents[2]
REPO = SETUP.parent
sys.path.insert(0, str(SETUP))

if not (REPO / "demo_app").is_dir():
    seed = Path(tempfile.mkdtemp(prefix="demo-seed-"))
    (seed / "index.html").write_text(
        """<!doctype html>
<html>
<head><meta charset="utf-8"><title>Demo</title>
<link rel="stylesheet" href="styles.css"></head>
<body>
<section id="pricing">
  <h2>Pricing</h2>
  <div class="tier"><h3>Starter</h3><p>EUR 9/mo</p></div>
  <div class="tier"><h3>Team</h3><p>EUR 29/mo</p></div>
  <div class="tier"><h3>Business</h3><p>EUR 59/mo</p></div>
</section>
</body>
</html>
""",
        encoding="utf-8",
    )
    (seed / "styles.css").write_text(
        "body { font-family: sans-serif; }\n"
        "#pricing { background: #fff; color: #222; }\n"
        ".tier { border: 1px solid #ddd; padding: 12px; margin: 8px; }\n",
        encoding="utf-8",
    )
    os.environ["DEMO_SEED"] = str(seed)

from backend.contracts import Task  # noqa: E402
from backend.runner import (  # noqa: E402
    live_path,
    merge,
    request_changes,
    reset_demo,
    start_task,
    worktree_path,
)


def emit(kind: str, task_id: str | None, data: dict) -> None:
    print(f"EVENT {kind} {task_id} {data}", flush=True)


def main() -> None:
    reset_demo()
    task = Task(
        id="T-1",
        raw_input="change the pricing section to dark mode and add a student tier",
        title="Dark pricing with a Student tier",
        scope="In #pricing only, dark background with light text, add a Student tier card at EUR 5/mo.",
        acceptance=["#pricing has a dark background", "A Student card is visible in #pricing"],
    )
    task = start_task(task, emit)
    print("--- worktree diff stat ---", flush=True)
    subprocess.run(
        [
            "git",
            "-c", "user.name=War Room Bot",
            "-c", "user.email=warroom@localhost",
            "diff",
            "--stat",
            "main",
        ],
        cwd=worktree_path(task.id),
        check=True,
    )
    task = request_changes(task, "make the student tier EUR 3 instead", emit)
    merge(task, emit)
    page = live_path() / "index.html"
    html = page.read_text(encoding="utf-8") if page.is_file() else ""
    print("Student" in html)


if __name__ == "__main__":
    main()
