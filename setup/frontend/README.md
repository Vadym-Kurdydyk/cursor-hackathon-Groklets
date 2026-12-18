# Role B: frontend contract

FastAPI serves `frontend/index.html` at `/` and everything in this folder at `/static/...`. No build step: plain HTML + JS (+ CSS).
Full contract: `backend/contracts.py`. Run the backend in fake mode to develop: `FAKE=1 uv run uvicorn backend.app:app --reload --port 8000`.

## Read
- `GET /events`: Server-Sent Events, `new EventSource('/events')`. Each message is `{id, ts, type, task_id, data}`. Past events replay on connect.
  - `feedback.received`, `task.scoped`, `task.question`, `preview.ready`, `task.merged` carry `data.task` (the full Task): update the card from it.
  - `task.question` → `data.question`. Show it, with an answer box.
  - `run.progress` → `data.text` (client view), `data.raw` (engineer view).
  - `run.failed` → `data.error`.
  - `preview.ready` → `data.preview_url` (iframe), `data.before_png`, `data.after_png` (may be empty in fake mode).
  - `task.merged` → reload the live iframe with a cache-buster: `/live/?t=<now>`.
- `GET /tasks`, `GET /tasks/{id}`: current Task objects (status: scoping | needs_answer | running | review | changes_requested | merged | failed).
- Iframes: `/live/` (main site), `/preview/{id}/` (task branch).

## Write
- `POST /feedback`: multipart form: `text`, optional `audio` (voice note file), optional `image` (screenshot), optional `pin_x`, `pin_y` (0..1 fractions of the preview), `selector` (nearest section id like `#pricing`). Returns the new Task.
- `POST /tasks/{id}/answer`: JSON `{"answer": "..."}` (only when status is needs_answer).
- `POST /tasks/{id}/approve`: only when status is review.
- `POST /tasks/{id}/request-changes`: JSON `{"feedback": "..."}` (only when status is review).
- 409 = wrong status for that button: disable buttons by status instead.
