# Role C2: Demo app + previews + screenshots

**Owner:** _name_  **Status:** 🔴 not started / 🟡 in progress / 🟢 demo-ready
**Owns folders:** `demo_app/` (repo root), `setup/backend/preview/`
**Works with:** C1 (runner). Split agreed below; don't edit `setup/backend/runner/`.

## Mission
Build the small website the agent edits, and everything the client looks at to judge a change: the live site at `/live`, each task's branch preview at `/preview/{id}`, and before/after screenshots.

## Inputs → outputs (contract: PLAN.md)
- In: the task id and worktree path from C1 (`runner.worktree_path(task_id)`), plus the pin selector from the Task.
- Out: `preview.ready` with `before_png`, `after_png` and `preview_url`. Static routes `/live` and `/preview/{id}`, plus the PNG files.

## Interface with C1 (agree on this first, 5 minutes)
- C2 provides `preview.capture_before_after(task_id: str, selector: str | None) -> tuple[str, str]`: it screenshots main `demo_app/` (before) and `worktree_path(id)/demo_app` (after), the pinned section if a selector is given, otherwise the full page.
- C2 provides `preview.mount(app)`, which the lead calls once in `app.py` to add `/live` and `/preview/{id}`.
- Until C1 lands, test with a hand-made copy of `demo_app/` in a temporary folder.

## Checklist
- [ ] MUST, FIRST (everyone needs it by ~13:45): seed `demo_app/`: a static SaaS landing page (hero, features, pricing with 3 tiers, footer), one `index.html` + one `styles.css`. Use clear section ids (`#hero`, `#features`, `#pricing`, `#footer`) so pins and Grok tasks can name them. Keep it small so Grok edits it in 60-90 s.
- [ ] MUST: serve `/live` (main `demo_app/`) and `/preview/{id}` (task worktree's `demo_app/`) as static files, no caching
- [ ] MUST: before/after screenshots with Playwright (section or full page) → PNG paths
- [ ] MUST: emit `preview.ready` (or return the data to C1 so it can)
- [ ] SHOULD: screenshots fast enough (<5 s); reuse one browser
- [ ] SHOULD: `/live` reloads cleanly after merge (cache-busting query param)
- [ ] COULD: pixel-diff highlight on the after image

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/seed-app` | | | |
| 2 | `grok/preview` | | | |

## Checkpoints
- 13:45 `demo_app/` on main · 14:30 screenshots of two folders work
- 15:30 real loop · 16:30 freeze

## Log
- _hh:mm_ —
