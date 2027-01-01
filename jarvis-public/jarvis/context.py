"""What a skill receives for one user message."""
from . import gemini


class Context(object):
    def __init__(self, text, history, cfg, session_id=""):
        self.text = text              # what the user said or typed (canonical command after NLU)
        self.history = history        # recent turns: [{"role": "user"|"assistant", "content": "..."}]
        self.cfg = cfg                # config.json values (with defaults filled in)
        self.session_id = session_id
        self.intent = None            # IntentResult from NLU layer (optional)

    def ask(self, system, user_text=None, history=None, web=None, max_tokens=None):
        """Ask Gemini. Returns (reply_text, model_used). Raises gemini.GeminiError."""
        return gemini.ask(
            self.cfg, system,
            self.history if history is None else history,
            self.text if user_text is None else user_text,
            web=web, max_tokens=max_tokens)
