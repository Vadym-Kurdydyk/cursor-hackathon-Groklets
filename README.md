# Cursor Hackathon: Groklets

**Run it yourself:** see [SETUP.md](SETUP.md).

**Project: Plainspeak**, a zero-terminal client war room (Imploa "Beyond the Terminal"): clients drop a voice note, screenshot or comment on a live preview, and a Grok Build agent patches the code, shows a before/after, and waits for Approve. Plan: [PLAN.md](PLAN.md) · Role docs: [roles/](roles/) · Dev kit: [setup/](setup/)

## The project

### Problem
Non-technical clients and PMs hate GitHub issues, pull requests and terminals. Developers hate translating vague feedback ("make the button pop more") into tickets. Every small change becomes a slow back-and-forth.

### Solution
Plainspeak is a shared visual workspace, a client **war room**. The client drops a voice note, a screenshot or a plain-English comment pinned on the live website. Grok turns it into a scoped task, and an AI agent (Grok Build, running headless in its own git worktree) changes the code in the background. The client sees a before/after and a live preview link, then clicks **Approve** or **Request changes**. Nobody touches a terminal.

**Demo moment:** a judge plays the annoying client: *"change the pricing section to dark mode and add a student tier"*. The agent picks it up, the preview updates live, and the judge clicks Approve.

### How it works: one loop
1. **Feedback:** a voice note, a screenshot, a comment pinned on the preview, or a live voice conversation with a Mazed Percept-1 agent that talks it through and sends one request when you say "finish".
2. **Scope:** Grok turns it into a task (title, scope, acceptance criteria), or asks one clarifying question if the request is too vague.
3. **Run:** a new git worktree and branch `task/<id>`; Grok Build runs headless and its progress streams into the task card.
4. **Review:** a branch preview plus before/after screenshots.
5. **Decide:** Approve merges the branch into main and the live site updates. Request changes resumes the same Grok session on the same branch, then back to step 4.

### Who does what
| Step | Done by |
|---|---|
| Live voice conversation: listens, talks back, asks follow-ups, sends one request when the client says "finish" | **Mazed Percept-1** voice agent ([`setup/mazed_agent/`](setup/mazed_agent/)) |
| Turns the request into a scoped task (title, scope, acceptance criteria), or asks one clarifying question | **Grok** (`GROK_MODEL`, xAI API) |
| Transcribes a voice note recorded in the web UI | **Grok** speech-to-text |
| Edits the website in its own git worktree, resumes on "request changes" | **Grok Build** CLI, headless |
| Before/after screenshots | Playwright |

Mazed is the client's voice: it turns a spoken conversation into one clear request and posts it to the same `/feedback` endpoint the web UI uses. If Grok's scoping asks a question, Mazed reads it out and sends the spoken answer back; it also reports progress and takes "approve" or "change this" by voice.

### What the client sees vs. what happens underneath
| Client sees | Under the hood |
|---|---|
| A task card | a git branch + worktree + Grok Build session |
| "Agent is working…" | `grok -p ... --output-format json` streaming |
| Before / after | Playwright screenshots of main vs. the branch preview |
| Approve | `git merge` into main, the live preview reloads |
| Request changes | `grok -r <session_id>` continues the same session |

### Trust and safety
- Client feedback, screenshots and transcripts are untrusted **data**: they're quoted inside a fixed task prompt, never run as instructions.
- Grok edits only inside the task's worktree of `demo_app/`, with the sandbox on; there are no secrets in `demo_app/`.
- Nothing reaches the live site without a human Approve. Every task keeps its feedback, branch, session id and diff as an audit trail.
- The browser never gets `XAI_API_KEY`; all Grok calls happen on the server.
- A fixed safety gate checks every agent change before it is committed: scripts, event handlers, frames, forms and external URLs are rejected and the task fails.
- The live site and previews are served with a no-script Content-Security-Policy, and screenshots run with JavaScript off.
- The voice agent only helps with changes to the page, never repeats its instructions, and approves only on a clear "approve".

### Stack
Python FastAPI + one static HTML/JS page (no build step), live updates over SSE, state in memory + JSON. Grok via `xai-sdk`, with model IDs only through `GROK_MODEL` / `GROK_VOICE_MODEL`. Grok Build CLI 2.0.21 for the coding agent, Playwright for screenshots. Live voice: Mazed Percept-1 (`livekit-plugins-mazed`) in a LiveKit Cloud room, see [`setup/mazed_agent/`](setup/mazed_agent/).

### Roles
| Role | What it does | Owns |
|---|---|---|
| A: Feedback → task | Turns messy feedback into a clear task, or asks one question | `setup/backend/scoping/` |
| B: Workspace UI | The page: live preview, comment pins, task cards, before/after, Approve | `setup/frontend/` |
| C1: Agent runner | Worktree + branch, headless Grok Build run, merge, resume | `setup/backend/runner/` |
| C2: Demo app + previews | The landing page the agent edits, `/live` + `/preview/{id}`, screenshots | `demo_app/`, `setup/backend/preview/` |
| D: Demo, pitch, trust | Organisers, demo script, README, backup video, submission | `README.md`, `docs/` |
| Lead (Vadym) | Shared contract, FastAPI app, merges | `setup/backend/app.py`, `contracts.py` |

Plain-language guide to picking a role: [roles/README.md](roles/README.md). Contract, timeline and decisions: [PLAN.md](PLAN.md).

### Timeline (today)
15:30 full loop connected · **16:30 feature freeze** · 17:00 backup video · **17:30 submit** (deadline 18:00)

### Optional, only after the loop works
Langfuse tracing, Daytona sandbox per run, undo via `git revert`.

### What's next
The full "Brief to Build" loop: an AI intake call (Mazed) that writes the spec, a plan approved in plain language, and provenance from every pixel back to the call.

## Team
| Member | What they did | Folder |
|---|---|---|
| [@Vadym-Kurdydyk](https://github.com/Vadym-Kurdydyk) | Team lead: plan and contracts, backend, orchestrating the Grok Build agents (runner, preview, scoping), Mazed voice agent integration, safety | [`Vadym-Kurdydyk/`](Vadym-Kurdydyk/) |
| [@KyryloBulyk](https://github.com/KyryloBulyk) | Slack commenting, and translating the client's approved changes into engineering-friendly language | [`KyryloBulyk/`](KyryloBulyk/) |
| [@Valerii-Oliinyk](https://github.com/Valerii-Oliinyk) | Site appearance and front end; version control of the site (initial, previous and current versions, revert) | [`Valerii-Olyinyk/`](Valerii-Olyinyk/) |
| [@GabDrago](https://github.com/GabDrago) | Mazed integration: researched Percept-1 and wrote the voice agent brief | [`Gabriel/`](Gabriel/) |

## How to use this repo
- Each person works in their own folder.
- Describe your project in `<your-folder>/PROJECT.md`. It already has the template filled in.
- The blank template is in [`TEMPLATE.md`](TEMPLATE.md).
- New teammate? Make a folder named after your GitHub handle, copy `TEMPLATE.md` into it as `PROJECT.md`, and add yourself to the table above.
