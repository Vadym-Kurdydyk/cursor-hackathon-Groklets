# Role A: Feedback → scoped task

**Owner:** _name_  **Status:** 🔴 not started / 🟡 in progress / 🟢 demo-ready
**Owns folder:** `setup/backend/scoping/`

## Mission
Turn messy client feedback (voice note, screenshot, comment pinned on the preview) into a small, buildable Task with acceptance criteria, or ask exactly one clarifying question when it is too vague.

## Inputs → outputs (contract: PLAN.md)
- In: `POST /feedback` payload (text | audio | image, optional pin `{x, y, selector}`), answers via `POST /tasks/{id}/answer`.
- Out: `scope_feedback(...) -> Task | Question`; lead's app emits `task.scoped` / `task.question`.
- Gets the current `demo_app/` HTML as context so tasks name real sections.

## Checklist
- [ ] MUST: text comment → Task (title, scope, acceptance[]) via Grok structured output; model from `GROK_MODEL`
- [ ] MUST: feedback wrapped as quoted untrusted data; fixed system prompt; injection test ("ignore previous instructions…") yields a normal task or a refusal
- [ ] MUST: vagueness check → one clarifying question ("make it pop" → "Bigger button, brighter colour, or both?")
- [ ] SHOULD: voice note → text (Grok STT/voice per docs; check docs first) → same path
- [ ] SHOULD: screenshot (+ pin) → Grok vision → same path
- [ ] COULD: Mazed agent channel: client calls in feedback; tool call hits `POST /feedback`

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/scoping` | | | |

## Checkpoints
- 13:45 "change the pricing section to dark mode and add a student tier" → sensible Task JSON
- 15:30 wired into the real loop · 16:30 freeze

## Log
- _hh:mm_ —
