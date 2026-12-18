"""War Room backend. Owned by the lead: ask before changing.

Run (from setup/):   uv run uvicorn backend.app:app --reload --port 8000
Then open http://localhost:8000  (B's frontend/index.html if present, else a small dev page).

Flow: POST /feedback -> scoping -> runner -> preview -> client approves or requests changes.
Each role module (backend/scoping, backend/runner, backend/preview) is used if it imports;
otherwise a fake stand-in below simulates it, so every role can work against the others today.
Force all fakes with FAKE=1. Fake step delay: FAKE_DELAY seconds (default 1).
"""
from __future__ import annotations

import asyncio
import importlib
import os
import threading
import time
from contextlib import asynccontextmanager
from itertools import count
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.contracts import EventType, Pin, ScopeResult, Task, new_event

load_dotenv()

SETUP_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SETUP_DIR.parent
DEMO_APP = REPO_DIR / "demo_app"
FRONTEND = SETUP_DIR / "frontend"
UPLOADS = SETUP_DIR / "data" / "uploads"
FAKE_DELAY = float(os.getenv("FAKE_DELAY", "1"))

# ---------------------------------------------------------------- role modules or fakes


def _load(name: str):
    if os.getenv("FAKE") == "1":
        return None
    try:
        mod = importlib.import_module(f"backend.{name}")
    except ModuleNotFoundError as e:
        if e.name and e.name.startswith(f"backend.{name}"):
            return None
        raise  # the module exists but is broken: fail loudly
    return mod if getattr(mod, "READY", True) else None  # stubs set READY = False until they work


class FakeScoping:
    @staticmethod
    def scope_feedback(task: Task, page_html: str) -> ScopeResult:
        time.sleep(FAKE_DELAY)
        text = task.raw_input.strip()
        if len(text.split()) < 4:
            return ScopeResult(question=f'[fake] Can you say a bit more about "{text}"? Which section, and what should change?')
        return ScopeResult(title=f"[fake] {text[:60]}", scope=f"[fake] Change the page so that: {text}",
                           acceptance=["[fake] The requested change is visible on the page"])

    @staticmethod
    def apply_answer(task: Task, answer: str, page_html: str) -> ScopeResult:
        task.raw_input = f"{task.raw_input} ({answer})"
        return ScopeResult(title=f"[fake] {task.raw_input[:60]}", scope=f"[fake] {task.raw_input}",
                           acceptance=["[fake] The requested change is visible on the page"])


class FakeRunner:
    @staticmethod
    def start_task(task: Task, emit) -> Task:
        task.branch = f"task/{task.id}"
        task.session_id = task.session_id or f"fake-session-{task.id}"
        emit("run.started", task.id, {"branch": task.branch, "session_id": task.session_id})
        for step in ["Reading the page", "Editing the pricing section", "Checking the result"]:
            time.sleep(FAKE_DELAY)
            emit("run.progress", task.id, {"text": f"[fake] {step}…", "raw": {"step": step}})
        emit("run.finished", task.id, {"session_id": task.session_id, "summary": "[fake] done"})
        return task

    @staticmethod
    def request_changes(task: Task, feedback: str, emit) -> Task:
        return FakeRunner.start_task(task, emit)

    @staticmethod
    def merge(task: Task, emit) -> str:
        time.sleep(FAKE_DELAY)
        return "fake000"

    @staticmethod
    def worktree_path(task_id: str) -> Path:
        return REPO_DIR


class FakePreview:
    @staticmethod
    def mount(app: FastAPI) -> None:
        if DEMO_APP.is_dir():
            app.mount("/live", StaticFiles(directory=DEMO_APP, html=True), name="live")
        else:
            app.add_api_route("/live", lambda: HTMLResponse("<h1>demo_app/ not seeded yet (role C2)</h1>"))
        app.add_api_route("/preview/{task_id}", lambda task_id: HTMLResponse(f"<h1>[fake] preview of {task_id}</h1>"))

    @staticmethod
    def capture_before_after(task_id: str, selector: Optional[str]) -> tuple[str, str]:
        return "", ""


scoping = _load("scoping") or FakeScoping
runner = _load("runner") or FakeRunner
preview = _load("preview") or FakePreview
MODES = {n: ("fake" if m.__class__ is type and m.__name__.startswith("Fake") else "real")
         for n, m in {"scoping": scoping, "runner": runner, "preview": preview}.items()}

# ---------------------------------------------------------------- state + event bus

TASKS: dict[str, Task] = {}
_task_ids = count(1)
_history: list[str] = []                 # every event as JSON, replayed to late subscribers
_subscribers: set[asyncio.Queue] = set()
_loop: Optional[asyncio.AbstractEventLoop] = None
_lock = threading.Lock()


def emit(type: EventType, task_id: Optional[str] = None, data: Optional[dict] = None) -> None:
    """Thread-safe: role code calls this from worker threads."""
    ev = new_event(type, task_id, data).model_dump_json()
    with _lock:
        _history.append(ev)
    if _loop is None:
        return
    for q in list(_subscribers):
        _loop.call_soon_threadsafe(q.put_nowait, ev)


def _set(task: Task, status: str, note: Optional[str] = None) -> None:
    task.status = status  # type: ignore[assignment]
    if note:
        task.history.append(note)


def live_dir() -> Path:
    """The site the client sees at /live: the demo repo's main branch once the runner is real, else the seed."""
    return runner.live_path() if hasattr(runner, "live_path") else DEMO_APP


def _page_html() -> str:
    f = live_dir() / "index.html"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def _apply_scope(task: Task, res: ScopeResult) -> bool:
    """Returns True if the task is ready to build."""
    if res.question:
        task.question = res.question
        _set(task, "needs_answer", f"Question for you: {res.question}")
        emit("task.question", task.id, {"question": res.question, "task": task.model_dump()})
        return False
    task.question = None
    task.title, task.scope, task.acceptance = res.title, res.scope, res.acceptance
    _set(task, "running", f"Scoped: {res.title}")
    emit("task.scoped", task.id, {"task": task.model_dump()})
    return True


def _build(task: Task, feedback: Optional[str] = None) -> None:
    try:
        _set(task, "running")
        updated = runner.request_changes(task, feedback, emit) if feedback else runner.start_task(task, emit)
        task.branch, task.session_id = updated.branch, updated.session_id
        before, after = preview.capture_before_after(task.id, task.pin.selector if task.pin else None)
        task.preview_url, task.before_png, task.after_png = f"/preview/{task.id}/", before, after
        _set(task, "review", "Ready for your review")
        emit("preview.ready", task.id, {"preview_url": task.preview_url, "before_png": before, "after_png": after,
                                         "task": task.model_dump()})
    except Exception as e:  # show failures in plain language instead of hanging the card
        _set(task, "failed", "Something went wrong while building this change.")
        emit("run.failed", task.id, {"error": f"{type(e).__name__}: {e}"})


def _flow_new(task: Task) -> None:
    try:
        if _apply_scope(task, scoping.scope_feedback(task, _page_html())):
            _build(task)
    except Exception as e:
        _set(task, "failed", "I couldn't understand this feedback.")
        emit("run.failed", task.id, {"error": f"{type(e).__name__}: {e}"})


def _flow_answer(task: Task, answer: str) -> None:
    try:
        if _apply_scope(task, scoping.apply_answer(task, answer, _page_html())):
            _build(task)
    except Exception as e:
        _set(task, "failed", "I couldn't understand this answer.")
        emit("run.failed", task.id, {"error": f"{type(e).__name__}: {e}"})


def _flow_merge(task: Task) -> None:
    try:
        sha = runner.merge(task, emit)
        _set(task, "merged", "Live on the site")
        emit("task.merged", task.id, {"commit": sha, "task": task.model_dump()})
    except Exception as e:
        _set(task, "failed", "Merging this change failed.")
        emit("run.failed", task.id, {"error": f"{type(e).__name__}: {e}"})


def _spawn(fn, *args) -> None:
    asyncio.get_running_loop().create_task(asyncio.to_thread(fn, *args))

# ---------------------------------------------------------------- app


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _loop
    _loop = asyncio.get_running_loop()
    yield


app = FastAPI(title="Zero-Terminal Client War Room", lifespan=lifespan)
preview.mount(app)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "modes": MODES, "tasks": len(TASKS)}


@app.get("/events")
async def events() -> StreamingResponse:
    q: asyncio.Queue = asyncio.Queue()
    with _lock:
        backlog = list(_history)
    _subscribers.add(q)

    async def stream():
        try:
            for ev in backlog:
                yield f"data: {ev}\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"data: {ev}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            _subscribers.discard(q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/dev/reset")
def dev_reset() -> dict:
    """Rehearsal helper: re-seed the demo site and forget all tasks. Reload the page afterwards."""
    if hasattr(runner, "reset_demo"):
        runner.reset_demo()
    TASKS.clear()
    with _lock:
        _history.clear()
    return {"ok": True}


@app.get("/tasks")
def list_tasks() -> list[Task]:
    return list(TASKS.values())


@app.get("/tasks/{task_id}")
def get_task(task_id: str) -> Task:
    return _get(task_id)


def _get(task_id: str) -> Task:
    if task_id not in TASKS:
        raise HTTPException(404, "unknown task")
    return TASKS[task_id]


async def _save(upload: Optional[UploadFile], task_id: str, kind: str) -> Optional[str]:
    if upload is None or not upload.filename:
        return None
    UPLOADS.mkdir(parents=True, exist_ok=True)
    suffix = Path(upload.filename).suffix.lower()[:8] or ".bin"
    path = UPLOADS / f"{task_id}-{kind}{suffix}"   # never trust the client's filename
    path.write_bytes(await upload.read())
    return str(path)


@app.post("/feedback")
async def feedback(
    text: str = Form(""),
    pin_x: Optional[float] = Form(None),
    pin_y: Optional[float] = Form(None),
    selector: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
) -> Task:
    task_id = f"T-{next(_task_ids)}"
    files = [p for p in [await _save(audio, task_id, "audio"), await _save(image, task_id, "image")] if p]
    if not text.strip() and not files:
        raise HTTPException(400, "send text, a voice note or a screenshot")
    source = "voice" if audio and audio.filename else "screenshot" if image and image.filename else "comment"
    pin = Pin(x=pin_x, y=pin_y, selector=selector) if pin_x is not None and pin_y is not None else None
    task = Task(id=task_id, source=source, raw_input=text.strip()[:4000], attachments=files, pin=pin,
                history=["Got your feedback"])
    TASKS[task_id] = task
    emit("feedback.received", task_id, {"task": task.model_dump()})
    _spawn(_flow_new, task)
    return task


class AnswerIn(BaseModel):
    answer: str


class ChangesIn(BaseModel):
    feedback: str


@app.post("/tasks/{task_id}/answer")
async def answer(task_id: str, body: AnswerIn) -> Task:
    task = _get(task_id)
    if task.status != "needs_answer":
        raise HTTPException(409, f"task is {task.status}, not waiting for an answer")
    emit("task.answered", task_id, {"answer": body.answer})
    _set(task, "scoping", f"You answered: {body.answer}")
    _spawn(_flow_answer, task, body.answer[:2000])
    return task


@app.post("/tasks/{task_id}/approve")
async def approve(task_id: str) -> Task:
    task = _get(task_id)
    if task.status != "review":
        raise HTTPException(409, f"task is {task.status}, not in review")
    emit("task.approved", task_id, {})
    _set(task, "running", "Approved: putting it live")
    _spawn(_flow_merge, task)
    return task


@app.post("/tasks/{task_id}/request-changes")
async def request_changes(task_id: str, body: ChangesIn) -> Task:
    task = _get(task_id)
    if task.status != "review":
        raise HTTPException(409, f"task is {task.status}, not in review")
    emit("task.changes_requested", task_id, {"feedback": body.feedback})
    _set(task, "changes_requested", f"You asked for changes: {body.feedback}")
    _spawn(_build, task, body.feedback[:2000])
    return task


# ---------------------------------------------------------------- UI: B's frontend, else a dev page

DEV_PAGE = """<!doctype html><meta charset=utf-8><title>War Room (dev)</title>
<style>body{font:14px system-ui;margin:20px;display:grid;grid-template-columns:1fr 1fr;gap:20px}
iframe{width:100%;height:80vh;border:1px solid #ccc}pre{background:#111;color:#0f0;padding:8px;height:60vh;overflow:auto}</style>
<div><b>Live site</b> (<a href=/live/ target=_blank>/live</a>)<iframe src=/live/></iframe></div>
<div><form id=f><input name=text size=50 placeholder="change the pricing section to dark mode and add a student tier">
<button>Send feedback</button></form><p>Dev page: role B replaces this with setup/frontend/index.html.
<a href=/health>/health</a> · <a href=/tasks>/tasks</a></p><pre id=log></pre></div>
<script>
f.onsubmit=async e=>{e.preventDefault();await fetch('/feedback',{method:'POST',body:new FormData(f)});f.reset()};
new EventSource('/events').onmessage=m=>{const e=JSON.parse(m.data);
log.textContent+=`${e.ts.slice(11)} ${e.type} ${e.task_id||''} ${JSON.stringify(e.data.text||e.data.question||e.data.error||'')}\\n`;
log.scrollTop=1e9;if(e.type==='task.merged')document.querySelector('iframe').src='/live/?t='+Date.now()};
</script>"""


@app.get("/")
def index():
    page = FRONTEND / "index.html"
    return FileResponse(page) if page.exists() else HTMLResponse(DEV_PAGE)


if FRONTEND.is_dir():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
