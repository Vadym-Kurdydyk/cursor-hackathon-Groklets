# Plainspeak

**Tell your website what to change, in plain words. An AI agent builds it, you approve it.**

A zero-terminal client war room for the Imploa "Beyond the Terminal" track (Grok Build Hackathon Vienna 2026, team Groklets). Clients give feedback by talking to a voice agent, dropping a voice note or screenshot, or pinning a comment on the live site. A Grok Build agent patches the code, shows a before/after, and waits for Approve.

**Run it yourself:** see [SETUP.md](SETUP.md).

![Plainspeak: live site on the left, a finished task on the right](docs/img/app-dark.png)

## The project

### Problem
Non-technical clients and PMs hate GitHub issues, pull requests and terminals. Developers hate translating vague feedback ("make the button pop more") into tickets. Every small change becomes a slow back-and-forth.

### Solution
Plainspeak is a shared visual workspace, a client **war room**. The client talks the change through with a voice agent, or drops a voice note, a screenshot or a plain-English comment pinned on the live website. Grok turns it into a scoped task, and an AI agent (Grok Build, running headless in its own git worktree) changes the code in the background. The client sees a before/after and a live preview, then clicks **Approve** or **Request changes**. After the call, Grok writes a technical spec for the engineers. Nobody touches a terminal.

**Demo moment:** a judge plays the annoying client: *"change the pricing section to dark mode and add a student tier"*. The agent picks it up, the preview updates live, and the judge says or clicks Approve.

### How it works: one loop
```mermaid
flowchart LR
    A["Client talks to Mazed<br/>or drops a note, screenshot, pin"] --> B["Grok scopes it<br/>into a task"]
    B -->|too vague| Q["One clarifying question"] --> B
    B --> C["Grok Build edits the site<br/>in its own git worktree"]
    C --> D["Before / after<br/>+ live preview"]
    D -->|Request changes| C
    D -->|Approve| E["Merged: live on the site"]
    E --> F["Grok writes a<br/>technical handoff spec"]
```

1. **Feedback:** a live voice conversation with a Mazed Percept-1 agent (it talks it through and sends one request when you say "finish"), a voice note, a screenshot, or a comment pinned on the preview.
2. **Scope:** Grok turns it into a task (title, scope, acceptance criteria), or asks one clarifying question if the request is too vague.
3. **Run:** a new git worktree and branch `task/<id>`; Grok Build runs headless and its progress streams into the task card.
4. **Review:** a branch preview plus before/after screenshots.
5. **Decide:** Approve merges the branch into main and the live site updates. Request changes resumes the same Grok session on the same branch, then back to step 4.
6. **Handoff:** when the call ends, Grok turns the conversation, the tasks and the git diffs into an engineering-friendly technical spec.

### Before / after
A real task from today, "Simplify the pricing plans": remove the Starter plan, make Pro free, and keep a Student plan cheaper than the rest.

| Before | After |
|---|---|
| ![Before](docs/img/before.png) | ![After](docs/img/after.png) |

### Who does what
| Step | Done by |
|---|---|
| Live voice conversation: listens, talks back, asks follow-ups, sends one request when the client says "finish" | **Mazed Percept-1** voice agent ([`setup/mazed_agent/`](setup/mazed_agent/)) |
| Turns the request into a scoped task (title, scope, acceptance criteria), or asks one clarifying question | **Grok** (`GROK_MODEL`, xAI API) |
| Transcribes a voice note recorded in the web UI | **Grok** speech-to-text |
| Edits the website in its own git worktree, resumes on "request changes" | **Grok Build** CLI, headless |
| Writes the technical handoff spec after the call | **Grok** ([`setup/backend/handoff/`](setup/backend/handoff/)) |
| Before/after screenshots | Playwright |

Mazed is the client's voice: it turns a spoken conversation into one clear request and posts it to the same `/feedback` endpoint the web UI uses. If Grok's scoping asks a question, Mazed reads it out and sends the spoken answer back; it also reports progress and takes "approve" or "change this" by voice.

### What the client sees vs. what happens underneath
| Client sees | Under the hood |
|---|---|
| A task card | a git branch + worktree + Grok Build session |
| "Agent is working…" | `grok -p ... --output-format streaming-json`, streamed over SSE |
| Before / after | Playwright screenshots of main vs. the branch preview |
| Approve | `git merge` into main, the live preview reloads |
| Request changes | `grok -r <session_id>` continues the same session |
| Initial / Previous / Current tabs, "Return to previous" | snapshots of the site's versions, one-click revert |

### Trust and safety
- Client feedback, screenshots and transcripts are untrusted **data**: they're quoted inside a fixed task prompt, never run as instructions.
- Grok Build may only edit files in the task's `demo_app/` worktree: no shell, no web, no sub-agents. There are no secrets in `demo_app/`.
- A fixed safety gate checks every agent change before it is committed: scripts, event handlers, frames, forms and external URLs are rejected and the task fails.
- The live site and previews are served with a no-script Content-Security-Policy, and screenshots run with JavaScript off.
- The voice agent only helps with changes to the page, never repeats its instructions, and approves only on a clear "approve".
- Nothing reaches the live site without a human Approve. Every task keeps its feedback, branch, session id and diff as an audit trail.
- The browser never gets `XAI_API_KEY`; all Grok calls happen on the server.

### Stack
Python FastAPI + one static HTML/JS page (no build step, light and dark theme), live updates over SSE, state in memory + JSON. Grok through the OpenAI SDK pointed at the xAI API, with model IDs only through `GROK_MODEL` / `GROK_VOICE_MODEL`. Grok Build CLI 2.0.21 for the coding agent, Playwright for screenshots. Live voice: Mazed Percept-1 (`livekit-plugins-mazed`) in a LiveKit Cloud room.

## How we built it
- **Agents building the product.** An orchestrating agent planned the work, wrote the contracts and reviewed every change. Most of the code was written by headless Grok Build agents, each in its own git worktree and branch, then reviewed, tested and merged.
- **One frozen contract.** `setup/backend/contracts.py` fixed the task model and each module's functions at the start. The app ran on fake stand-ins from the first hour, and each role swapped in its real module when it was ready, so the loop always worked end to end.
- **One owner per folder.** Each role owned one folder, which kept merge conflicts away while four people and several agents worked in parallel.
- **The site is a separate repo.** The demo site lives in its own git repo with a worktree per task, so a client's request can never touch Plainspeak's own code.
- **Safety by construction.** Tight edit permissions for the agent, a deterministic safety gate, a no-script CSP, and a human approval before anything goes live.

### Roles
| Role | What it does | Owns |
|---|---|---|
| A: Feedback → task | Turns messy feedback into a clear task, or asks one question | `setup/backend/scoping/` |
| B: Workspace UI | The page: live preview, comment pins, task cards, before/after, Approve | `setup/frontend/` |
| C1: Agent runner | Worktree + branch, headless Grok Build run, merge, resume | `setup/backend/runner/` |
| C2: Demo app + previews | The landing page the agent edits, `/live` + `/preview/{id}`, screenshots, versions | `demo_app/`, `setup/backend/preview/` |
| D: Demo, pitch, trust | Organisers, demo script, README, backup video, submission | `README.md`, `docs/` |
| Voice + handoff | Mazed voice agent, technical spec after the call | `setup/mazed_agent/`, `setup/backend/handoff/` |
| Lead | Shared contract, FastAPI app, merges | `setup/backend/app.py`, `contracts.py` |

Contract, timeline and decisions: [PLAN.md](PLAN.md). Role docs: [roles/](roles/).

## What's next
- Post the handoff spec to Slack or a ticket system automatically (the hook is in place).
- One continuous conversation per client instead of one task per request.
- Provenance from every pixel back to the call, and milestone approvals that can trigger invoicing.

## Team
| Member | What they did |
|---|---|
| [@Vadym-Kurdydyk](https://github.com/Vadym-Kurdydyk) | Team lead: plan and contracts, backend, orchestrating the Grok Build agents (runner, preview, scoping), Mazed voice agent integration, safety |
| [@KyryloBulyk](https://github.com/KyryloBulyk) | Handoff: turns the client's call and the approved changes into an engineering-friendly technical spec (Slack posting prepared) |
| [@Valerii-Oliinyk](https://github.com/Valerii-Oliinyk) | Site appearance and front end; version control of the site (initial, previous and current versions, revert) |
| [@GabDrago](https://github.com/GabDrago) | Mazed integration: researched Percept-1 and wrote the voice agent brief |
