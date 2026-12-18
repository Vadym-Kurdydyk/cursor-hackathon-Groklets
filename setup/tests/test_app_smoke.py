"""Smoke test: the full fake loop through the War Room API. Run: uv run pytest tests/test_app_smoke.py -q"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `backend` importable from setup/

os.environ["FAKE"] = "1"
os.environ["FAKE_DELAY"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import app  # noqa: E402


def wait_for(client, task_id, status, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        task = client.get(f"/tasks/{task_id}").json()
        if task["status"] == status:
            return task
        time.sleep(0.05)
    raise AssertionError(f"{task_id} stuck in {task['status']}, wanted {status}")


def test_fake_loop():
    with TestClient(app) as c:
        assert c.get("/health").json()["modes"] == {"scoping": "fake", "runner": "fake", "preview": "fake"}
        assert c.get("/").status_code == 200

        # vague feedback -> clarifying question -> answer -> review
        t = c.post("/feedback", data={"text": "make it pop", "pin_x": "0.4", "pin_y": "0.7", "selector": "#pricing"}).json()
        wait_for(c, t["id"], "needs_answer")
        assert c.post(f"/tasks/{t['id']}/answer", json={"answer": "bigger buy button in the pricing section"}).status_code == 200
        wait_for(c, t["id"], "review")

        # clear feedback -> review -> request changes -> review -> approve -> merged
        t = c.post("/feedback", data={"text": "change the pricing section to dark mode and add a student tier"}).json()
        task = wait_for(c, t["id"], "review")
        assert task["branch"] == f"task/{t['id']}" and task["preview_url"] == f"/preview/{t['id']}/"
        assert c.post(f"/tasks/{t['id']}/request-changes", json={"feedback": "student tier should be 5 EUR"}).status_code == 200
        wait_for(c, t["id"], "review")
        assert c.post(f"/tasks/{t['id']}/approve").status_code == 200
        wait_for(c, t["id"], "merged")
        assert c.post(f"/tasks/{t['id']}/approve").status_code == 409  # gate: only from review

        assert c.post("/feedback", data={"text": "  "}).status_code == 400
