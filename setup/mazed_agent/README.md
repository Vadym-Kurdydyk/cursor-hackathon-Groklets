# Mazed voice layer

A website client talks to a Mazed voice agent, which calls the War Room FastAPI backend.

The client talks the change through first. Nothing is sent until they say finish, that's it, send it, done, or go ahead.
The agent then reads that one request back and sends it.

The backend must be running: `uv run uvicorn backend.app:app --port 8000`

Test the tools: `cd setup && uv run python mazed_agent/try_tools.py`

Voice agent: install livekit-agents and the Mazed beta plugin, create a LiveKit Cloud project, and set `MAZED_API_KEY`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and `BACKEND_URL` in `setup/.env`.

Start it with `uv run python mazed_agent/agent.py dev` and join the room from the LiveKit Agents Playground.

Percept-1 beta is English only, voices are derek or sophie, and there is no console mode.

Fallback with no code: Mazed's "API call" tool can POST to `/feedback` directly.
