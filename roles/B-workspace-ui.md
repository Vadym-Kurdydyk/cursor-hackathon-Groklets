# Role B: Workspace UI

**Owner:** _name_  **Status:** 🔴 not started / 🟡 in progress / 🟢 demo-ready
**Owns folder:** `setup/frontend/` (static HTML/JS served by FastAPI, no build step)

## Mission
The War Room page: a live preview the client can click and comment on, task cards that show the agent working in plain language, a before/after view, and big Approve / Request changes buttons. Zero terminal, zero GitHub jargon on the client side.

## Inputs → outputs (contract: PLAN.md)
- In: SSE `GET /events`, `GET /tasks`, iframes `/live` and `/preview/{id}`.
- Out: `POST /feedback` (comment pin / voice recording / screenshot upload), `/tasks/{id}/answer|approve|request-changes`.

## Checklist
- [ ] MUST: layout: live preview (left), task feed (right), input bar (comment + mic + upload)
- [ ] MUST: click-to-comment pin on the preview (x/y + nearest section selector) → `POST /feedback`
- [ ] MUST: task card states: scoping → question → agent working (streamed plain-language steps) → review → merged
- [ ] MUST: review view: before/after (side-by-side or slider) + branch preview link + Approve / Request changes
- [ ] MUST: live preview reloads on `task.merged`
- [ ] SHOULD: mic button records a voice note (MediaRecorder) and uploads it
- [ ] SHOULD: "Engineer view" toggle shows branch, session id, diff, raw events
- [ ] COULD: confetti-free polish: clear typography, big buttons, works on a projector

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/ui-shell` | | | |

## Checkpoints
- 13:45 page renders fake events from the lead's emitter
- 15:30 real loop · 16:30 freeze

## Log
- _hh:mm_ —
