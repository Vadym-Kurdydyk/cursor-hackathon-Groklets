"""Sync HTTP tools for the Zero-Terminal Client War Room backend."""

import json
import os
import time
from pathlib import Path
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BACKEND_URL = (os.getenv("BACKEND_URL") or "http://localhost:8000").rstrip("/")
_TOTAL_S = 30.0
_POLL_S = 25.0
_INTERVAL_S = 1.0
_REQUEST_S = 8.0


def _error(message: str) -> str:
    text = " ".join(str(message).split()) or "request failed"
    if len(text) > 180:
        text = text[:177] + "..."
    return json.dumps({"error": text})


def _plain(detail: object) -> str:
    if isinstance(detail, str):
        text = detail
    elif isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if isinstance(item, dict) and item.get("msg"):
                parts.append(str(item["msg"]))
            else:
                parts.append(str(item))
        text = "; ".join(parts)
    else:
        text = str(detail)
    return " ".join(text.split())


def _error_detail(response: httpx.Response) -> str:
    detail: object = None
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and "detail" in body:
        detail = body["detail"]
    if detail is not None:
        text = _plain(detail)
    else:
        text = " ".join((response.text or "").split())
    return text or f"HTTP {response.status_code}"


def _call(method: str, path: str, *, timeout: float, **kwargs) -> dict | str:
    if timeout <= 0:
        return _error("timed out")
    try:
        with httpx.Client(base_url=BACKEND_URL, timeout=httpx.Timeout(timeout)) as client:
            response = client.request(method, path, **kwargs)
    except httpx.TimeoutException:
        return _error("backend timed out")
    except httpx.HTTPError:
        return _error("could not reach the backend")
    if response.is_error:
        return _error(_error_detail(response))
    try:
        body = response.json()
    except ValueError:
        return _error("backend returned invalid JSON")
    if not isinstance(body, dict):
        return _error("backend returned an unexpected payload")
    return body


def _preview(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    if value.startswith("http://") or value.startswith("https://"):
        return value
    path = value if value.startswith("/") else f"/{value}"
    return f"{BACKEND_URL}{path}"


def _clip(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False)
    if len(raw.encode("utf-8")) <= 1024:
        return raw
    step = payload.get("last_step") or ""
    if not isinstance(step, str):
        step = str(step)
    payload["last_step"] = ""
    best = json.dumps(payload, ensure_ascii=False)
    if len(best.encode("utf-8")) > 1024:
        return _error("response too large")
    lo, hi = 0, len(step)
    while lo <= hi:
        mid = (lo + hi) // 2
        payload["last_step"] = step[:mid]
        candidate = json.dumps(payload, ensure_ascii=False)
        if len(candidate.encode("utf-8")) <= 1024:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _summarize(task: dict) -> str:
    history = task.get("history") or []
    last = history[-1] if isinstance(history, list) and history else ""
    question = task.get("question")
    if question is not None and not isinstance(question, str):
        question = str(question)
    payload = {
        "id": task.get("id"),
        "status": task.get("status"),
        "title": task.get("title") if isinstance(task.get("title"), str) else task.get("title") or "",
        "question": question,
        "preview_url": _preview(task.get("preview_url")),
        "last_step": last if isinstance(last, str) else str(last),
    }
    if not isinstance(payload["title"], str):
        payload["title"] = str(payload["title"])
    return _clip(payload)


def _task_path(task_id: str, suffix: str = "") -> str:
    return f"/tasks/{quote(str(task_id), safe='')}{suffix}"


def _poll_while_scoping(task: dict, started: float) -> dict | str:
    poll_until = min(time.monotonic() + _POLL_S, started + _TOTAL_S)
    hard_stop = started + _TOTAL_S
    while task.get("status") == "scoping":
        now = time.monotonic()
        if now >= poll_until or now >= hard_stop:
            break
        time.sleep(min(_INTERVAL_S, poll_until - now, hard_stop - now))
        if time.monotonic() >= hard_stop:
            break
        task_id = task.get("id")
        if not task_id:
            break
        left = hard_stop - time.monotonic()
        if left < 0.5:
            break
        fetched = _call(
            "GET",
            _task_path(str(task_id)),
            timeout=min(_REQUEST_S, left),
        )
        if isinstance(fetched, str):
            break
        task = fetched
    return task


def _finish(result: dict | str, started: float, task_id: str | None = None) -> str:
    if isinstance(result, str):
        return result
    if task_id and not result.get("id"):
        result = {**result, "id": task_id}
    polled = _poll_while_scoping(result, started)
    if isinstance(polled, str):
        return polled
    return _summarize(polled)


def submit_feedback(text: str, selector: str | None = None) -> str:
    try:
        started = time.monotonic()
        left = _TOTAL_S
        files: dict = {"text": (None, str(text)[:1000])}
        if selector is not None:
            files["selector"] = (None, selector)
        result = _call("POST", "/feedback", timeout=min(_REQUEST_S, left), files=files)
        return _finish(result, started)
    except Exception:
        return _error("feedback failed")


def answer_question(task_id: str, answer: str) -> str:
    try:
        if not str(task_id).strip():
            return _error("missing task id")
        started = time.monotonic()
        result = _call(
            "POST",
            _task_path(task_id, "/answer"),
            timeout=min(_REQUEST_S, _TOTAL_S),
            json={"answer": str(answer)[:600]},
        )
        return _finish(result, started, task_id)
    except Exception:
        return _error("answer failed")


def get_task_status(task_id: str) -> str:
    try:
        if not str(task_id).strip():
            return _error("missing task id")
        result = _call("GET", _task_path(task_id), timeout=_REQUEST_S)
        if isinstance(result, str):
            return result
        return _summarize(result)
    except Exception:
        return _error("status failed")


def approve_task(task_id: str) -> str:
    try:
        if not str(task_id).strip():
            return _error("missing task id")
        result = _call("POST", _task_path(task_id, "/approve"), timeout=_REQUEST_S)
        if isinstance(result, str):
            return result
        return _summarize(result)
    except Exception:
        return _error("approve failed")


def request_task_changes(task_id: str, feedback: str) -> str:
    try:
        if not str(task_id).strip():
            return _error("missing task id")
        result = _call(
            "POST",
            _task_path(task_id, "/request-changes"),
            timeout=_REQUEST_S,
            json={"feedback": str(feedback)[:600]},
        )
        if isinstance(result, str):
            return result
        return _summarize(result)
    except Exception:
        return _error("change request failed")
