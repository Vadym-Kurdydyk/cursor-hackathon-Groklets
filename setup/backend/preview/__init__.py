"""Role C2: serve the live site and task previews, take before/after screenshots.

Contract: backend/contracts.py. READY stays False until the lead flips it;
until then app.py keeps its fake preview.

Paths: if backend.runner.READY, live_dir() is runner.live_path() and
task_dir(task_id) is runner.worktree_path(task_id) / "demo_app".
Otherwise the live site is <repo>/demo_app and task previews 404.
"""
from __future__ import annotations

import html
import re
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from playwright.sync_api import sync_playwright

from backend.preview import versions

READY = True

SETUP = Path(__file__).resolve().parents[2]
REPO = SETUP.parent
SHOTS = SETUP / "data" / "shots"

NO_PREVIEW = "No preview for this task yet"
_TASK_ID = re.compile(r"^T-\d+$")
# Called from worker threads. Sync Playwright is not thread-safe, so one lock
# and a browser that is launched and closed inside each call.
_browser_lock = threading.Lock()
_NO_STORE = "no-store"


def live_dir() -> Path:
    from backend import runner

    if getattr(runner, "READY", False):
        return Path(runner.live_path())
    return REPO / "demo_app"


def task_dir(task_id: str) -> Optional[Path]:
    from backend import runner

    if not getattr(runner, "READY", False):
        return None
    return Path(runner.worktree_path(task_id)) / "demo_app"


# Agent-written pages are served from the War Room's own origin: no script may run there
# (it could call /tasks/*/approve), and nothing may load from or send data to other hosts.
_CSP = ("default-src 'self'; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:")


def _headers() -> dict[str, str]:
    return {"Cache-Control": _NO_STORE, "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff"}


def _html(message: str, status: int = 404) -> HTMLResponse:
    body = f"<!doctype html><meta charset=\"utf-8\"><title>{status}</title><p>{html.escape(message)}</p>"
    return HTMLResponse(body, status_code=status, headers=_headers())


def _contained(root: Path, candidate: Path) -> bool:
    try:
        return candidate.is_relative_to(root)
    except (OSError, ValueError):
        return False


def _safe(base: Path, rel: str) -> Optional[Path]:
    """Resolved file inside base, or None. An empty relative path is index.html."""
    rel = (rel or "").replace("\\", "/").lstrip("/")
    if rel in ("", "."):
        rel = "index.html"
    if "\x00" in rel:
        return None
    root = base.resolve()
    try:
        candidate = (root / rel).resolve()
    except (OSError, ValueError):
        return None
    if not _contained(root, candidate):
        return None
    if candidate.is_dir():
        try:
            candidate = (candidate / "index.html").resolve()
        except (OSError, ValueError):
            return None
        if not _contained(root, candidate):
            return None
    if not candidate.is_file():
        return None
    return candidate


def _serve(base: Optional[Path], rel: str, missing: str) -> Response:
    if base is None or not Path(base).is_dir():
        return _html(missing)
    found = _safe(Path(base), rel)
    if found is None:
        return _html("Not found")
    return FileResponse(found, headers=_headers())


def _live_redirect() -> Response:
    return RedirectResponse("/live/", status_code=302, headers=_headers())


def _live_file(rel: str = "") -> Response:
    if rel in ("", ".", "index.html"):
        versions.sync_versions(live_dir)
    return _serve(live_dir(), rel, "No live site yet")


def _versions_status() -> Response:
    return JSONResponse(versions.sync_versions(live_dir), headers=_headers())


def _versions_revert() -> Response:
    try:
        status = versions.revert_to_previous(live_dir)
    except versions.NoPreviousVersion as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409, headers=_headers())
    return JSONResponse(status, headers=_headers())


def _version_redirect(slot: str) -> Response:
    if slot not in versions.SLOTS:
        return _html("Not found")
    return RedirectResponse(f"/versions/{slot}/", status_code=302, headers=_headers())


def _version_file(slot: str, rel: str = "") -> Response:
    if slot not in versions.SLOTS:
        return _html("Not found")
    return _serve(versions.slot_dir(slot, live_dir), rel, "No saved version in this tab")


def _preview_redirect(task_id: str) -> Response:
    if _TASK_ID.fullmatch(task_id) is None:
        return _html(NO_PREVIEW)
    return RedirectResponse(f"/preview/{task_id}/", status_code=302, headers=_headers())


def _preview_file(task_id: str, rel: str = "") -> Response:
    if _TASK_ID.fullmatch(task_id) is None:
        return _html(NO_PREVIEW)
    return _serve(task_dir(task_id), rel, NO_PREVIEW)


def _shots(name: str) -> Response:
    if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
        return _html("Not found")
    root = SHOTS.resolve()
    try:
        candidate = (root / name).resolve()
    except (OSError, ValueError):
        return _html("Not found")
    if not _contained(root, candidate) or not candidate.is_file():
        return _html("Not found")
    media = "image/png" if candidate.suffix.lower() == ".png" else None
    return FileResponse(candidate, media_type=media, headers=_headers())


def mount(app: FastAPI) -> None:
    """Add /live, /preview/{task_id}, /shots, and /versions. Every response is Cache-Control: no-store."""
    app.add_api_route("/live", _live_redirect, methods=["GET"])
    app.add_api_route("/live/{rel:path}", _live_file, methods=["GET"])
    app.add_api_route("/preview/{task_id}", _preview_redirect, methods=["GET"])
    app.add_api_route("/preview/{task_id}/{rel:path}", _preview_file, methods=["GET"])
    app.add_api_route("/shots/{name}", _shots, methods=["GET"])
    app.add_api_route("/versions", _versions_status, methods=["GET"])
    app.add_api_route("/versions/revert", _versions_revert, methods=["POST"])
    app.add_api_route("/versions/{slot}", _version_redirect, methods=["GET"])
    app.add_api_route("/versions/{slot}/{rel:path}", _version_file, methods=["GET"])


def _one(browser, index: Path, dest: Path, selector: Optional[str]) -> None:
    page = browser.new_page(viewport={"width": 1280, "height": 800}, java_script_enabled=False)  # never run agent-written JS
    try:
        page.goto(index.resolve().as_uri(), wait_until="load")
        if selector:
            try:  # the selector comes from the client's pin: fall back to the full page if it is bad
                loc = page.locator(selector).first
                if loc.count():
                    loc.screenshot(path=str(dest), timeout=5000)
                    return
            except Exception:
                pass
        page.screenshot(path=str(dest), full_page=True)
    finally:
        page.close()


def _shoot(before: Path, before_out: Path, after: Path, after_out: Path, selector: Optional[str]) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            _one(browser, before, before_out, selector)
            _one(browser, after, after_out, selector)
        finally:
            browser.close()


def capture_before_after(task_id: str, selector: Optional[str]) -> tuple[str, str]:
    """Screenshot live (before) and the task site (after). Return the /shots/ URLs.

    A selector that matches is captured with element.screenshot; otherwise the full page.
    File names include a timestamp so a later request-changes round is a new URL.
    """
    if _TASK_ID.fullmatch(task_id) is None:
        raise RuntimeError("Unknown task.")
    before_page = (Path(live_dir()) / "index.html").resolve()
    after_root = task_dir(task_id)
    after_page = None if after_root is None else (Path(after_root) / "index.html").resolve()
    if not before_page.is_file():
        raise RuntimeError("Live page is missing.")
    if after_page is None or not after_page.is_file():
        raise RuntimeError("Task preview page is missing.")
    with _browser_lock:
        SHOTS.mkdir(parents=True, exist_ok=True)
        n = time.time_ns()
        while (SHOTS / f"{task_id}-before-{n}.png").exists() or (SHOTS / f"{task_id}-after-{n}.png").exists():
            n += 1
        before_name = f"{task_id}-before-{n}.png"
        after_name = f"{task_id}-after-{n}.png"
        _shoot(before_page, SHOTS / before_name, after_page, SHOTS / after_name, selector)
    return f"/shots/{before_name}", f"/shots/{after_name}"
