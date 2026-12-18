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
- [ ] COULD (after 15:30): Mazed agent channel: client calls the Mazed agent, says the feedback, the agent sends it to us as a task (see below)

## Mazed integration (optional, Mazed prize)
Status 18 Dec: public docs are a placeholder ("coming soon"); no API reference, webhook format, MCP guide or embed snippet. Public pages mention a no-code Agent Canvas (app.mazed.ai), deploy to phone/web/video, "Native Actions" incl. "API calls", 50+ connectors, and MCP tool calls (blog, no setup details). Role D asks the Mazed team; build only after their answers.
Options, most likely to work first:
1. **Native Action "API call"** → our `POST /feedback` (JSON `{text, source: "voice"}`) through a public tunnel to FastAPI. Validate and treat the body as untrusted data like any feedback.
2. **MCP**: our `setup/mcp_server/` exposes `submit_feedback(text)`; Mazed agent connects to it. Only if their canvas accepts a custom MCP server URL.
3. **Fallback**: Mazed web call as is, paste the transcript into our feedback box (weak for the Mazed prize, but shows it).
Sources: https://www.mazed.ai/docs · https://www.mazed.ai/blog/building-ai-agents-with-mcp · https://mazed.ai/pricing

## Grok task queue
| # | Worktree / branch | Task given to Grok | Acceptance check | State |
|---|---|---|---|---|
| 1 | `grok/scoping` | | | |

## Checkpoints
- 13:45 "change the pricing section to dark mode and add a student tier" → sensible Task JSON
- 15:30 wired into the real loop · 16:30 freeze

## Log
- _hh:mm_ —
