"""Role C2: serve the live site and task previews, take before/after screenshots. Contract: backend/contracts.py.

Set READY = True once these work; until then app.py uses its fake preview (which already serves
demo_app/ at /live if the folder exists).

Rules:
- Main site = <repo>/demo_app (app.DEMO_APP). Task site = runner.worktree_path(task_id) / "demo_app".
- No caching on /live and /preview/* (the client must see changes right away).
- Screenshots with Playwright (Python). Add it via `uv add playwright` only after telling the lead
  (pyproject.toml is shared), then `uv run playwright install chromium`. Reuse one browser; aim < 5 s.
- Save PNGs under setup/data/shots/ (git-ignored) and serve them, e.g. at /shots/<file>.png.
"""
from typing import Optional

from fastapi import FastAPI

READY = False


def mount(app: FastAPI) -> None:
    """Add routes to the app (called once at startup):
      GET /live/...                  files of the main demo_app/ (index.html at /live/)
      GET /preview/{task_id}/...     files of that task's worktree demo_app/ (index.html at /preview/T-1/)
      GET /shots/...                 the screenshot PNGs
    All with Cache-Control: no-store. 404 in plain words if the task has no worktree.
    """
    raise NotImplementedError


def capture_before_after(task_id: str, selector: Optional[str]) -> tuple[str, str]:
    """Screenshot main (before) and the task's worktree (after).

    If selector (e.g. "#pricing") exists on the page, screenshot that element; else the full page.
    Return (before_png_url, after_png_url), e.g. ("/shots/T-1-before.png", "/shots/T-1-after.png").
    Raise if the page can't be rendered (app.py turns it into run.failed).
    """
    raise NotImplementedError
