# Role C: Agent runner

**Owner:** _name_  **Status:** 🔴 not started / 🟡 in progress / 🟢 demo-ready
**Owns folders:** `setup/backend/runner/`, `demo_app/`

## Mission
For each scoped Task, run Grok Build in the background without anyone seeing a terminal: isolated worktree and branch, headless run, branch preview, before/after screenshots; merge on Approve, resume the same session on Request changes.

## Inputs → outputs (contract: PLAN.md)
- In: Task (from A via lead's app), approve / request-changes calls.
- Out: `run.started|progress|finished|failed`, `preview.ready` (with before/after PNG paths), `task.merged`. Task gets `branch`, `session_id`, `preview_url`.

## Grok Build usage (verified, grok 2.0.21; re-check `grok --help` if a flag fails)
`grok -p "<task prompt>" --output-format json --permission-mode acceptEdits --max-turns <n> --cwd <worktree>`; follow-up `grok -r <session_id> -p "<feedback>"`. `--sandbox <PROFILE>` if it works headless. Never `--always-approve`. Each worktree must be trusted (`grok --trust`) or pre-trusted.

## Checklist
- [ ] MUST: seed `demo_app/`: static SaaS landing page (hero, features, pricing: 3 tiers, footer), one HTML + one CSS file
- [ ] MUST: `start_task(task)`: `git worktree add` on `task/<id>` → `grok -p` → parse JSON → progress events → commit with task id
- [ ] MUST: serve branch preview at `/preview/{id}` and main at `/live`
- [ ] MUST: before/after screenshots (Playwright, the section or full page)
- [ ] MUST: approve → merge into main (ff or merge commit), remove worktree, `task.merged`
- [ ] MUST: request changes → `grok -r <session_id>` in the same worktree → new preview
- [ ] SHOULD: run timeout + one automatic retry; failure event in plain language
- [ ] SHOULD: pre-warm (worktree pool or trusted template) so the demo run starts instantly
- [ ] COULD: Daytona sandbox per run; `git revert` undo

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/seed-app` | | | |
| 2 | `grok/runner` | | | |

## Checkpoints
- 13:45 one headless run on `demo_app` produces a commit + parsed JSON + session id
- 15:30 real loop · 16:30 freeze

## Log
- _hh:mm_ —
