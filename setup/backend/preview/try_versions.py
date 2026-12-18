"""Acceptance check for the local version manager (initial, previous, current + revert).

From setup/:  uv run python backend/preview/try_versions.py

Creates an isolated temporary git demo_repo + versions directory, verifies:
- initial seed -> initial == current, previous is empty, can_revert is False
- first merge -> previous == initial, current == v1, can_revert is True
- second merge -> initial stays v0, previous == v1, current == v2
- revert -> current becomes v1, v2 is deleted, previous is empty, can_revert is False,
            and demo_repo main branch is reset to v1 so future client tasks branch from v1
- reset -> initial & current reset to new seed, previous is empty
- FastAPI routes: GET /versions, GET /versions/{slot}/, POST /versions/revert, Cache-Control: no-store
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import backend.preview as preview  # noqa: E402
import backend.preview.versions as versions  # noqa: E402

_GIT = ["git", "-c", "user.name=War Room Bot", "-c", "user.email=warroom@localhost"]


def _git(args: list[str], cwd: Path) -> str:
    return subprocess.run([*_GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _write_site(folder: Path, heading: str, css_color: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(
        f"<!doctype html><html><head><link rel='stylesheet' href='styles.css'></head>"
        f"<body><h1 id='hero'>{heading}</h1></body></html>\n",
        encoding="utf-8",
    )
    (folder / "styles.css").write_text(f"h1 {{ color: {css_color}; }}\n", encoding="utf-8")


def _merge_change(demo_repo: Path, branch: str, heading: str, css_color: str) -> None:
    _git(["checkout", "-b", branch, "main"], demo_repo)
    _write_site(demo_repo / "demo_app", heading, css_color)
    _git(["add", "-A", "demo_app"], demo_repo)
    _git(["commit", "-m", f"{branch}: {heading}"], demo_repo)
    _git(["checkout", "main"], demo_repo)
    _git(["merge", "--no-ff", branch, "-m", f"{branch}: {heading}"], demo_repo)
    _git(["branch", "-D", branch], demo_repo)


def main() -> int:
    orig_demo_repo = versions.DEMO_REPO
    orig_versions_dir = versions.VERSIONS_DIR
    orig_live_dir = preview.live_dir

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        demo_repo = tmp / "demo_repo"
        versions_dir = tmp / "versions"
        live_app = demo_repo / "demo_app"

        _write_site(live_app, "v0-initial", "#111111")
        _git(["init", "-b", "main"], demo_repo)
        _git(["add", "-A"], demo_repo)
        _git(["commit", "-m", "Seed demo site"], demo_repo)

        versions.DEMO_REPO = demo_repo
        versions.VERSIONS_DIR = versions_dir
        preview.live_dir = lambda: live_app

        try:
            app = FastAPI()
            preview.mount(app)
            with TestClient(app) as client:
                # 1. Initial state: initial & current = v0, previous = empty
                r = client.get("/versions")
                assert r.status_code == 200 and r.headers.get("cache-control") == "no-store"
                st = r.json()
                assert st["initial"]["exists"] is True
                assert st["current"]["exists"] is True
                assert st["previous"]["exists"] is False
                assert st["can_revert"] is False
                assert "v0-initial" in client.get("/versions/initial/").text
                assert "v0-initial" in client.get("/versions/current/").text
                assert client.get("/versions/previous/").status_code == 404
                assert "color: #111111" in client.get("/versions/initial/styles.css").text

                # 2. Merge T-1 -> v1
                _merge_change(demo_repo, "task/T-1", "v1-pricing", "#222222")
                st = client.get("/versions").json()
                assert st["initial"]["exists"] is True
                assert st["previous"]["exists"] is True
                assert st["current"]["exists"] is True
                assert st["can_revert"] is True
                assert "v0-initial" in client.get("/versions/initial/").text
                assert "v0-initial" in client.get("/versions/previous/").text
                assert "v1-pricing" in client.get("/versions/current/").text

                # 3. Merge T-2 -> v2
                _merge_change(demo_repo, "task/T-2", "v2-dark", "#333333")
                st = client.get("/versions").json()
                assert "v0-initial" in client.get("/versions/initial/").text
                assert "v1-pricing" in client.get("/versions/previous/").text
                assert "v2-dark" in client.get("/versions/current/").text

                # 4. Revert -> current becomes v1, v2 deleted, previous empty
                rev = client.post("/versions/revert")
                assert rev.status_code == 200
                st = rev.json()
                assert st["initial"]["exists"] is True
                assert st["previous"]["exists"] is False
                assert st["current"]["exists"] is True
                assert st["can_revert"] is False
                assert "v0-initial" in client.get("/versions/initial/").text
                assert client.get("/versions/previous/").status_code == 404
                assert "v1-pricing" in client.get("/versions/current/").text
                assert "v1-pricing" in client.get("/live/").text
                assert "v1-pricing" in (live_app / "index.html").read_text(encoding="utf-8")

                # Cannot revert again when previous is empty
                assert client.post("/versions/revert").status_code == 409

                # 5. Next client change T-3 applies to the new current (v1), not deleted v2 or initial v0
                _merge_change(demo_repo, "task/T-3", "v3-after-revert", "#444444")
                st = client.get("/versions").json()
                assert st["previous"]["exists"] is True
                assert st["can_revert"] is True
                assert "v0-initial" in client.get("/versions/initial/").text
                assert "v1-pricing" in client.get("/versions/previous/").text
                assert "v3-after-revert" in client.get("/versions/current/").text

                # 6. Path traversal & unknown slot checks
                assert client.get("/versions/unknown/").status_code == 404
                assert client.get("/versions/current/../../pyproject.toml", follow_redirects=False).status_code == 404

                # 7. Simulate /dev/reset
                shutil.rmtree(demo_repo, onerror=lambda f, p, _: (os.chmod(p, stat.S_IWRITE), f(p)))
                _write_site(live_app, "v0-fresh-reset", "#555555")
                _git(["init", "-b", "main"], demo_repo)
                _git(["add", "-A"], demo_repo)
                _git(["commit", "-m", "Seed demo site"], demo_repo)
                st = client.get("/versions").json()
                assert st["previous"]["exists"] is False
                assert st["can_revert"] is False
                assert "v0-fresh-reset" in client.get("/versions/initial/").text
                assert "v0-fresh-reset" in client.get("/versions/current/").text

            print("ok")
            return 0
        finally:
            versions.DEMO_REPO = orig_demo_repo
            versions.VERSIONS_DIR = orig_versions_dir
            preview.live_dir = orig_live_dir


if __name__ == "__main__":
    raise SystemExit(main())
