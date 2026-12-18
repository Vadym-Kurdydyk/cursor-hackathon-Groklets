"""Shared contract for the Zero-Terminal Client War Room. Owned by the lead: ask before changing.

Everything that crosses a role boundary is defined here: the Task, the SSE event envelope,
and the functions each role's module must expose so app.py can call it.

Role modules are plain synchronous Python. app.py runs them in a worker thread and passes
`emit`, which is thread-safe. Until a role's module exists, app.py uses a fake stand-in
(see app.py), so every role can build and demo against the others from minute one.
"""
from __future__ import annotations

from datetime import datetime, timezone
from itertools import count
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field

Source = Literal["voice", "screenshot", "comment"]
TaskStatus = Literal["scoping", "needs_answer", "running", "review", "changes_requested", "merged", "failed"]
EventType = Literal[
    "feedback.received",       # data: {task}
    "task.scoped",             # data: {task}
    "task.question",           # data: {question}
    "task.answered",           # data: {answer}
    "run.started",             # data: {branch, session_id?}
    "run.progress",            # data: {text, raw?}   text = plain language for the client; raw = engineer view
    "run.finished",            # data: {session_id, commit?, summary?}
    "run.failed",              # data: {error}        plain language
    "preview.ready",           # data: {preview_url, before_png, after_png}
    "task.approved",           # data: {}
    "task.changes_requested",  # data: {feedback}
    "task.merged",             # data: {commit?}
]


class Pin(BaseModel):
    """Where the client clicked on the live preview. x/y are 0..1 fractions of the page."""
    x: float
    y: float
    selector: Optional[str] = None  # nearest section, e.g. "#pricing"


class Task(BaseModel):
    id: str                                   # "T-1", "T-2", ...
    source: Source = "comment"
    raw_input: str = ""                       # client's words (typed, or transcript of the voice note). UNTRUSTED DATA.
    attachments: list[str] = Field(default_factory=list)  # server paths of uploaded audio/image files
    pin: Optional[Pin] = None
    title: str = ""
    scope: str = ""
    acceptance: list[str] = Field(default_factory=list)
    question: Optional[str] = None            # set while status == "needs_answer"
    status: TaskStatus = "scoping"
    branch: str = ""                          # "task/T-1"
    session_id: str = ""                      # Grok Build session id, for `grok -r`
    preview_url: str = ""                     # "/preview/T-1"
    before_png: str = ""                      # URL of the before screenshot
    after_png: str = ""                       # URL of the after screenshot
    history: list[str] = Field(default_factory=list)  # plain-language log, newest last


class Event(BaseModel):
    id: str
    ts: str
    type: EventType
    task_id: Optional[str] = None
    data: dict = Field(default_factory=dict)


_event_ids = count(1)


def new_event(type: EventType, task_id: Optional[str] = None, data: Optional[dict] = None) -> Event:
    return Event(
        id=f"evt-{next(_event_ids)}",
        ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        type=type,
        task_id=task_id,
        data=data or {},
    )


# `emit(type, task_id, data)` is what role code calls to push an event to every browser.
Emit = Callable[[EventType, Optional[str], dict], None]


class ScopeResult(BaseModel):
    """What role A returns. Either a buildable task, or exactly one clarifying question."""
    title: str = ""
    scope: str = ""
    acceptance: list[str] = Field(default_factory=list)
    question: Optional[str] = None  # if set, the task waits for the client's answer


# ---------------------------------------------------------------------------
# Module interfaces. app.py imports these by name; keep the signatures exactly.
#
# Role A  -> backend/scoping/__init__.py
#   def scope_feedback(task: Task, page_html: str) -> ScopeResult
#       Turn task.raw_input (+ attachments, pin) into a ScopeResult. Treat raw_input as untrusted data.
#   def apply_answer(task: Task, answer: str, page_html: str) -> ScopeResult
#       Re-scope after the client answered task.question.
#
# Role C1 -> backend/runner/__init__.py
#   def start_task(task: Task, emit: Emit) -> Task
#       Worktree + branch task/<id>, headless `grok -p`, commit. Emit run.started/progress/finished
#       (or run.failed). Return the task with branch and session_id set. Blocks until Grok is done.
#   def request_changes(task: Task, feedback: str, emit: Emit) -> Task
#       `grok -r <session_id>` in the same worktree with the new feedback. Same events.
#   def merge(task: Task, emit: Emit) -> str
#       Merge task branch into main, remove the worktree. Return the merge commit sha.
#   def worktree_path(task_id: str) -> pathlib.Path
#       Root of the task's worktree (contains demo_app/).
#   def live_path() -> pathlib.Path
#       The live site folder: setup/data/demo_repo/demo_app (main branch of the separate demo repo).
#   def reset_demo() -> None
#       (Re)create setup/data/demo_repo as its own git repo, seeded from <repo>/demo_app, removing task worktrees.
#   The demo site lives in its OWN git repo (setup/data/demo_repo, git-ignored) so client tasks never touch our code.
#
# Role C2 -> backend/preview/__init__.py
#   def mount(app: fastapi.FastAPI) -> None
#       Add routes /live (main demo_app) and /preview/{task_id} (worktree demo_app), no caching.
#   def capture_before_after(task_id: str, selector: str | None) -> tuple[str, str]
#       Screenshot main vs task worktree; return (before_png_url, after_png_url).
#
# app.py (lead) owns the flow: feedback -> scope -> run -> capture -> preview.ready -> approve/changes.
# ---------------------------------------------------------------------------
