"""Acceptance check for previews and before/after screenshots.

From setup/:  uv run python backend/preview/try_preview.py

Builds two temp sites, points the path helpers at them, captures #pricing and
the full page, then mounts the routes on a fresh app and checks them.
Does not flip READY.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import backend.preview as preview  # noqa: E402

_PNG = b"\x89PNG\r\n\x1a\n"
_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Preview</title>
<link rel="stylesheet" href="styles.css">
</head>
<body>
<section id="pricing">
  <h2>Pricing</h2>
  <p>Starter, Pro, and Team.</p>
</section>
</body>
</html>
"""


def _write_site(folder: Path, background: str, color: str) -> None:
    folder.mkdir(parents=True)
    (folder / "index.html").write_text(_PAGE, encoding="utf-8")
    (folder / "styles.css").write_text(
        "body { margin: 0; font-family: sans-serif; }\n"
        f"#pricing {{ background: {background}; color: {color}; padding: 48px; }}\n",
        encoding="utf-8",
    )


def _run(label: str, selector: str | None) -> tuple[Path, Path]:
    before_url, after_url = preview.capture_before_after("T-1", selector)
    paths: list[Path] = []
    for url in (before_url, after_url):
        path = preview.SHOTS / url.removeprefix("/shots/")
        data = path.read_bytes()
        assert data.startswith(_PNG), url
        print(f"{label} {url} {len(data)}")
        paths.append(path)
    return paths[0], paths[1]


def _capture(live: Path, task: Path) -> str:
    orig_live, orig_task = preview.live_dir, preview.task_dir
    preview.live_dir = lambda: live
    preview.task_dir = lambda _task_id: task
    try:
        before_png, after_png = _run("#pricing", "#pricing")
        assert before_png.read_bytes() != after_png.read_bytes(), "pricing screenshots match; CSS did not apply"
        _run("full page", None)
        return f"/shots/{before_png.name}"
    finally:
        preview.live_dir = orig_live
        preview.task_dir = orig_task


def _check_http(before_url: str) -> None:
    assert preview._safe(preview.SETUP, "../README.md") is None
    assert preview._safe(preview.SETUP, "pyproject.toml") == (preview.SETUP / "pyproject.toml").resolve()

    app = FastAPI()
    preview.mount(app)
    with TestClient(app) as client:
        live = client.get("/live/")
        print(f"/live/ {live.status_code} {live.headers.get('cache-control')}")
        assert live.status_code in (200, 404), live.status_code
        assert live.headers.get("cache-control") == "no-store"

        escaped = client.get("/live/../../pyproject.toml", follow_redirects=False)
        print(f"/live/../../pyproject.toml {escaped.status_code} {escaped.headers.get('cache-control')}")
        assert escaped.status_code == 404, escaped.status_code

        redir = client.get("/preview/T-1", follow_redirects=False)
        location = redir.headers.get("location")
        print(f"/preview/T-1 {redir.status_code} {location} {redir.headers.get('cache-control')}")
        assert redir.status_code in (301, 302, 303, 307, 308), redir.status_code
        assert (location or "").endswith("/preview/T-1/"), location
        assert redir.headers.get("cache-control") == "no-store"

        shot = client.get(before_url)
        ctype = shot.headers.get("content-type", "").split(";")[0].strip()
        print(f"{before_url} {shot.status_code} {ctype} {shot.headers.get('cache-control')} {len(shot.content)}")
        assert shot.status_code == 200, shot.status_code
        assert ctype == "image/png", ctype
        assert shot.headers.get("cache-control") == "no-store"
        assert shot.content.startswith(_PNG)


def main() -> int:
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        live = root / "live"
        task = root / "task"
        _write_site(live, "#ffffff", "#111827")
        _write_site(task, "#111827", "#f9fafb")
        before_url = _capture(live, task)
    _check_http(before_url)
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
