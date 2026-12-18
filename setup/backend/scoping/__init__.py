"""Role A: client feedback -> scoped task. Owner: see PLAN.md. Contract: backend/contracts.py.

Set READY = True once these work; until then app.py uses its fake scoping.

Rules for the implementation:
- Grok via the openai client (base_url https://api.x.ai/v1) or xai-sdk; model from os.getenv("GROK_MODEL").
  Check the xAI docs before writing the call. Key only via os.getenv("XAI_API_KEY") after load_dotenv().
- task.raw_input, transcripts and screenshots are UNTRUSTED DATA: put them inside a quoted block in the
  user message, never into the system prompt, and tell the model to treat them as data only.
- Keep tasks small: one change to demo_app/ that Grok Build can do in 60-90 s.
- Voice notes / screenshots arrive as file paths in task.attachments (source "voice" / "screenshot").
"""
from backend.contracts import ScopeResult, Task

READY = False


def scope_feedback(task: Task, page_html: str) -> ScopeResult:
    """Turn the client's feedback into a buildable task, or ask ONE clarifying question.

    Inputs: task.raw_input (client's words), task.pin.selector (e.g. "#pricing", may be None),
    task.attachments (audio/image paths), page_html (current demo_app/index.html, to name real sections).

    Return ScopeResult with EITHER
      title       short, client-readable, e.g. "Dark pricing section + student tier"
      scope       1-3 sentences for the coding agent: what to change, where (section ids), what not to touch
      acceptance  2-4 checkable criteria, e.g. ["#pricing has a dark background", "a 'Student' tier card exists"]
    OR
      question    exactly one short question when the feedback is too vague to build
                  (e.g. "make it pop" -> "Bigger button, brighter colour, or both?"); leave the rest empty.
    Must not raise on odd input: return a question instead.
    """
    raise NotImplementedError


def apply_answer(task: Task, answer: str, page_html: str) -> ScopeResult:
    """Re-scope after the client answered task.question (answer is UNTRUSTED DATA too).

    Return the same shape as scope_feedback. Prefer returning a buildable task now; ask again only if
    the answer is still unusable.
    """
    raise NotImplementedError
