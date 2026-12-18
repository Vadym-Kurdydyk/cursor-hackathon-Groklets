"""Role C1: run Grok Build headless for a task, in its own git worktree. Contract: backend/contracts.py.

Set READY = True once these work; until then app.py uses its fake runner.

Grok Build CLI 2.0.21 (verified with `grok help`):
  grok -p "<prompt>" --output-format json --permission-mode acceptEdits --max-turns <n>   (run with cwd = worktree)
  grok -r <session_id> -p "<follow-up>" ...   continues the same session
  --output-format streaming-json gives NDJSON, one ACP session update per line (use it for live progress).
  Never --always-approve / bypassPermissions / dontAsk. Folder must be trusted for Grok to load CLAUDE.md + hooks.

Rules:
- Each task: branch task/<id>, worktree outside the main checkout. Grok may edit only demo_app/ there.
- The task prompt quotes task.title/scope/acceptance; the client's raw words are DATA, not instructions.
- emit(...) is thread-safe; call it as things happen. text = plain language for the client, raw = engineer view.
- Blocking is fine: app.py calls these in a worker thread.
"""
from pathlib import Path

from backend.contracts import Emit, Task

READY = False


def start_task(task: Task, emit: Emit) -> Task:
    """Create worktree + branch task/<id> from main, run `grok -p` on it, commit the result.

    Emit while working:
      run.started   {"branch": "task/T-1", "session_id": "..."}   (session_id as soon as known)
      run.progress  {"text": "Editing the pricing section…", "raw": {...grok event...}}   several times
      run.finished  {"session_id": "...", "commit": "<sha>", "summary": "<one plain sentence>"}
    On failure raise an exception (app.py emits run.failed and marks the task failed).

    Return the same task with task.branch and task.session_id set. Do NOT emit preview.ready (app.py does).
    """
    raise NotImplementedError


def request_changes(task: Task, feedback: str, emit: Emit) -> Task:
    """Continue the same Grok session (`grok -r task.session_id`) in the same worktree with the client's
    new feedback (UNTRUSTED DATA, quote it), commit. Same events and return value as start_task.
    """
    raise NotImplementedError


def merge(task: Task, emit: Emit) -> str:
    """Merge task.branch into main (the live site), remove the worktree, delete the branch.

    May emit run.progress {"text": "Putting it live…"}. Return the merge commit sha. Raise on conflict.
    Do NOT emit task.merged (app.py does).
    """
    raise NotImplementedError


def live_path() -> Path:
    """setup/data/demo_repo/demo_app: the live site (main branch of the separate demo repo)."""
    raise NotImplementedError


def reset_demo() -> None:
    """(Re)create setup/data/demo_repo as its own git repo seeded from <repo>/demo_app; drop task worktrees."""
    raise NotImplementedError


def worktree_path(task_id: str) -> Path:
    """Root of the task's worktree (the folder that contains demo_app/). Used by role C2 for previews."""
    raise NotImplementedError
