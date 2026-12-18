# Role C1: Agent runner (git + Grok Build)

**Owner:** _name_  **Status:** 🔴 not started / 🟡 in progress / 🟢 demo-ready
**Owns folder:** `setup/backend/runner/`
**Works with:** C2 (preview + demo app). Split agreed below; don't edit `setup/backend/preview/` or `demo_app/`.

## Mission
For each scoped Task, run Grok Build in the background without anyone seeing a terminal: an isolated worktree and branch, a headless run, progress events, and a commit. Merge on Approve; resume the same session on Request changes.

## Inputs → outputs (contract: PLAN.md)
- In: Task (from A via the lead's app), approve / request-changes calls.
- Out: `run.started|progress|finished|failed`, `task.merged`. Task gets `branch` and `session_id`.
- Calls C2's `capture_before_after(task_id, selector)` after each finished run; C2 emits `preview.ready`.

## Interface with C2 (agree on this first, 5 minutes)
- `runner.worktree_path(task_id) -> Path`: the task's worktree root. The branch preview is `worktree_path(id) / "demo_app"`, and main is `<repo>/demo_app`.
- C2 provides `preview.capture_before_after(task_id: str, selector: str | None) -> tuple[str, str]` (before_png, after_png). Until C2 lands it, call a stub that returns `("", "")`.

## Grok Build usage (grok 2.0.21; check `grok --help` before using any new flag)
`grok -p "<task prompt>" --output-format json --permission-mode acceptEdits --max-turns <n> --cwd <worktree>`; follow-up `grok -r <session_id> -p "<feedback>"`. Add `--sandbox <PROFILE>` if it works headless. Never `--always-approve`.
Trust: 2.0.21 has no `--trust` flag. Check with `grok inspect`; pre-trust a template worktree by running `grok` there once.
Client feedback goes into the prompt as quoted data inside a fixed template, never as instructions.

## Checklist
- [ ] MUST: `start_task(task)`: `git worktree add` on `task/<id>` → `grok -p` → parse JSON (session id, result) → `run.progress` events → commit with the task id → `run.finished`
- [ ] MUST: approve → merge `task/<id>` into main (ff or merge commit), remove worktree, `task.merged`
- [ ] MUST: request changes → `grok -r <session_id>` in the same worktree → commit → capture again
- [ ] MUST: failures emit `run.failed` with a plain-language reason
- [ ] SHOULD: run timeout + one automatic retry
- [ ] SHOULD: pre-warm (trusted worktree pool) so the demo run starts instantly
- [ ] COULD: Daytona sandbox per run; `git revert` undo

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/runner` | | | |

## Checkpoints
- 13:45 one headless run on `demo_app/` produces a commit + parsed JSON + session id
- 15:30 real loop · 16:30 freeze

## Log
- _hh:mm_ —
