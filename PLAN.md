# PLAN: Zero-Terminal Client War Room

Imploa track "Beyond the Terminal" + 1st place. This file is the source of truth for what we build.

## Pitch
**Problem:** Non-technical clients and PMs hate GitHub issues, PRs and terminals. Developers hate translating vague feedback ("make the button pop more") into tickets.
**Solution:** A shared visual workspace. The client drops a voice note, a screenshot or a plain-English comment pinned on the live preview. Grok turns it into a scoped task, an agent (Grok Build, headless, in its own git worktree) patches the code in the background, and the client sees a before/after diff plus a live preview link, then clicks **Approve** or **Request changes**. Nobody touches a terminal.
**Demo moment:** a judge plays the annoying client: "change the pricing section to dark mode and add a student tier". The agent picks it up, the preview updates live, the judge clicks Approve.

## The loop (the only thing we must ship)
1. **Feedback**: voice note / screenshot / comment pin on the preview → `feedback.received`
2. **Scope**: Grok turns it into a Task (title, scope, acceptance criteria) or asks one clarifying question → `task.scoped` / `task.question`
3. **Run**: new worktree + branch `task/<id>`, `grok -p` headless, JSON events streamed to the feed → `run.*`
4. **Review**: branch preview + before/after screenshots → `preview.ready`
5. **Decide**: Approve = merge branch into main, the live preview updates → `task.merged`. Request changes = `grok -r <session_id> "<feedback>"` on the same branch, back to step 4.

## How the UI maps onto git and Grok Build (say this to judges)
| Client sees | Under the hood |
|---|---|
| A task card | a git branch + worktree + Grok Build session |
| "Agent is working…" | `grok -p ... --output-format json` streaming |
| Before / after | Playwright screenshots of main vs branch preview |
| Approve | `git merge` into main, live preview reloads |
| Request changes | `grok -r <session_id>` continues the same session |

## Decisions
1. **Stack:** Python FastAPI + one static HTML/JS page (no build step), SSE for live updates, state in memory + JSON dump. Kit in `setup/` already has it wired.
2. **Seed app:** `demo_app/` = a small static SaaS landing page (hero, features, pricing with 3 tiers, footer). Small so Grok finishes in 60-90 s; pricing section so the demo line lands.
3. **Grok Build flags (verified, grok 2.0.21):** `-p/--single`, `--output-format json`, `-r/--resume`, `--permission-mode acceptEdits`, `--max-turns`, `--cwd`, `--sandbox <PROFILE>`, `--json-schema`. Never `--always-approve`.
4. **Model IDs:** only via `GROK_MODEL` (and `GROK_VOICE_MODEL` if we do STT through Grok). Check docs before API code.
5. **Optional, only after the loop is green (15:30):** Mazed agent as a "client calls in feedback" channel (Mazed prize), Langfuse trace, Daytona sandbox per run, undo via `git revert`.
6. **Cut:** intake call, live brief, plan lenses, Olostep enrichment, multi-user auth.

## Trust and safety (CTF judges will poke at it)
- Client feedback, screenshots and transcripts are untrusted **data**: quoted inside a fixed task prompt, never concatenated as instructions.
- Grok edits only inside the task's worktree of `demo_app/`; sandbox profile on; no secrets in `demo_app/`.
- Nothing reaches the live preview without a human Approve. Every task keeps its feedback, branch, session id and diff (audit trail).
- Browser never gets `XAI_API_KEY`; all Grok calls are server-side.

## Shared contract (lead owns `setup/backend/contracts.py`; frozen at 13:15)
Event envelope over SSE `GET /events`:
```json
{"id": "evt-12", "ts": "2026-12-18T13:05:00Z", "type": "task.scoped", "task_id": "T-3", "data": {}}
```
Types: `feedback.received`, `task.scoped`, `task.question`, `task.answered`, `run.started`, `run.progress`, `run.finished`, `run.failed`, `preview.ready`, `task.approved`, `task.changes_requested`, `task.merged`.

Task:
```json
{"id": "T-3", "source": "voice|screenshot|comment", "raw_input": "", "pin": {"x": 0.42, "y": 0.71, "selector": "#pricing"},
 "title": "", "scope": "", "acceptance": [""], "status": "scoping|needs_answer|running|review|changes_requested|merged|failed",
 "branch": "task/T-3", "session_id": "", "preview_url": "", "before_png": "", "after_png": "", "history": []}
```
**Code:** [`setup/backend/contracts.py`](setup/backend/contracts.py) is the exact contract (Task, events, and the function each role module must expose). [`setup/backend/app.py`](setup/backend/app.py) runs the flow and uses a fake stand-in for any role module that doesn't exist yet, so you can build against the others now. Each role folder already has its stub with the exact signatures and return values: `setup/backend/scoping/`, `runner/`, `preview/` (`__init__.py`, flip `READY = True` when yours works) and `setup/frontend/README.md`. Run from `setup/`: `uv run uvicorn backend.app:app --reload --port 8000`, then open http://localhost:8000 (dev page until B's `frontend/index.html` exists). `GET /health` shows which roles are real vs fake. Smoke test: `uv run pytest tests/test_app_smoke.py -q`.

HTTP: `POST /feedback` (multipart: `text`, `audio`, `image`, `pin_x`, `pin_y`, `selector`), `POST /tasks/{id}/answer` (JSON `{answer}`), `POST /tasks/{id}/approve`, `POST /tasks/{id}/request-changes` (JSON `{feedback}`), `GET /tasks`, static `/live` (main preview) and `/preview/{id}` (branch preview).

## Folder ownership (one agent per folder; see setup/CLAUDE.md)
New here? [roles/README.md](roles/README.md) explains each role in plain words. Pick one and put your name in the Owner column.

| Role | Doc | Owner | Owns |
|---|---|---|---|
| A Feedback → task | [roles/A-intake.md](roles/A-intake.md) | _tbd_ | `setup/backend/scoping/` |
| B Workspace UI | [roles/B-workspace-ui.md](roles/B-workspace-ui.md) | _tbd_ | `setup/frontend/` |
| C1 Agent runner | [roles/C1-runner.md](roles/C1-runner.md) | _tbd_ | `setup/backend/runner/` |
| C2 Demo app + previews | [roles/C2-preview.md](roles/C2-preview.md) | _tbd_ | `demo_app/` (repo root), `setup/backend/preview/` |
| D Demo, pitch, trust | [roles/D-demo-pitch.md](roles/D-demo-pitch.md) | _tbd_ | `README.md`, `docs/` |
| Lead | this file | Vadym | `setup/backend/app.py`, `setup/backend/contracts.py`, merges |

## Timeline
- **–13:15** Lead: contracts + FastAPI skeleton + fake event emitter. Owners claim roles.
- **13:15–15:30** A, B, C1, C2 build in parallel against the fake emitter (Grok worktrees). D: organiser questions, README skeleton, demo script, seed-app content.
- **15:30** Integration: real loop end to end.
- **15:30–16:30** Request-changes loop, before/after polish, clarifying question, optional extras.
- **16:30** FEATURE FREEZE · **17:00** record backup video · **17:30** submit (deadline 18:00).

## What's next (pitch close, 15 s)
The full "Brief to Build" loop: an AI intake call (Mazed) that writes the spec, a plan approved in plain language, and provenance from every pixel back to the call.
