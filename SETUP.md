# Setup: run the War Room yourself

Everything runs locally from the `setup/` folder. Linux or macOS; on Windows use WSL.

## 1. What you need
- git, Python 3.10 or newer, and [uv](https://docs.astral.sh/uv/)
- An xAI API key (for scoping the client's feedback and transcribing voice notes)
- Grok Build CLI 2.0.21, signed in (the coding agent that edits the site)
- Optional, for the live voice agent: a Mazed Percept-1 key (`mzd_...`) and a free [LiveKit Cloud](https://cloud.livekit.io) project

## 2. Install
```bash
git clone https://github.com/Vadym-Kurdydyk/cursor-hackathon-Groklets.git
cd cursor-hackathon-Groklets/setup
uv sync                                   # Python dependencies, incl. LiveKit + the Mazed plugin
uv run playwright install chromium        # browser for before/after screenshots
curl -fsSL https://x.ai/cli/unified/install.sh | bash -s 2.0.21   # Grok Build CLI
grok                                      # first run opens the browser to sign in, then quit
```

## 3. Configure
```bash
cp .env.example .env
```
Open `setup/.env` in an editor and fill in:

| Variable | Needed for | Example |
|---|---|---|
| `XAI_API_KEY` | scoping, voice notes | your key |
| `GROK_MODEL` | scoping | `grok-4.7` |
| `XAI_API_HOST` | optional, API host | `api.grok.com` (default) or `api.x.ai` |
| `MAZED_API_KEY` | live voice agent | `mzd_...` |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | live voice agent | from LiveKit Cloud, Settings, API Keys |

The `.env` file is ignored by git. Never commit it.

## 4. Run the War Room
```bash
cd setup
uv run uvicorn backend.app:app --port 8000
```
Open http://localhost:8000. To start from the clean sample site, reset it from a second terminal:
```bash
curl -X POST http://localhost:8000/dev/reset
```

Try the loop:
1. Type a request, for example *"change the pricing section to dark mode and add a student tier"*, and send it.
   You can also record a voice note, attach a screenshot, or pin a comment on the page.
2. Grok scopes it into a task, or asks one question if the request is too vague (try *"make it pop"*).
3. A Grok Build agent edits the site in its own git worktree. Progress streams into the task card (about a minute).
4. Compare before and after, then click **Approve** (the change goes live) or **Request changes** (the same agent session continues).

`http://localhost:8000/health` shows whether each part runs for real or as a stand-in.

## 5. Talk to it live (Mazed Percept-1)
With the backend running, start the voice agent in a second terminal:
```bash
cd setup
uv run python mazed_agent/agent.py dev
```
Wait for `registered worker`. Then open https://cloud.livekit.io, pick your project, go to **Agents** and press
**Start a session** (or use https://agents-playground.livekit.io), and allow the microphone.

Describe what you want changed and answer its questions. Say **"finish"** to send the request. The task appears
in the War Room; ask *"how's it going?"*, and say **"approve"** when the preview is ready.

## 6. Checks
```bash
cd setup
uv run pytest -q                          # smoke tests
uv run python scripts/doctor.py           # keys set or missing, models the key can use
uv run python mazed_agent/try_tools.py    # voice agent tools against the running backend
```

## If something goes wrong
| Symptom | Fix |
|---|---|
| Task card says the change failed | Read the message in the card. "Safety check blocked the change" means the agent tried to add a script or external link, which is on purpose. Otherwise check that `grok` is signed in. |
| Scoping always asks to retry | `XAI_API_KEY` or `GROK_MODEL` is missing or wrong; run `doctor.py`. |
| Voice agent: `MAZED_API_KEY is not set` or `ws_url is required` | The Mazed or LiveKit values are missing from `setup/.env`; restart the agent after adding them. |
| Voice agent: nobody answers | Check the agent terminal for `received job request`. If nothing appears, the session is in a different LiveKit project. |
| Old changes still on the site | `curl -X POST http://localhost:8000/dev/reset` |
