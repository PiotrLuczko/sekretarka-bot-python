import logging

from .base import ChatBackend

log = logging.getLogger("sekretarkabot.ai.openrouter")

DEFAULT_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "google/gemma-4-e4b"
REASONING_OFF = "off"
REASONING_ON = "on"
REASONING_EFFORT = "low"


class OpenRouterBackend(ChatBackend):
    name = "openrouter"
    # /key validates the API key and is tiny; /models is public (so it says
    # nothing about the key) and weighs ~1 MB, too much to poll every minute.
    health_path = "/key"

    def __init__(self, api_key, model=DEFAULT_MODEL, base_url=DEFAULT_URL,
                 temperature=0.7, max_tokens=200, reasoning=REASONING_OFF):
        """reasoning: REASONING_OFF or REASONING_ON (ai.conf openrouter_reasoning)."""
        super().__init__(base_url, model, api_key=api_key,
                         temperature=temperature, max_tokens=max_tokens)
        self.reasoning = reasoning

    def _request_options(self):
        # Reasoning models (e.g. GLM) think within max_tokens, leaving a short
        # chat reply too few tokens: it gets cut mid-sentence or comes back empty.
        # Some of them refuse to switch it off, so "on" asks for as little as
        # they allow: at the default (medium) effort GLM used up all 1000 tokens
        # on long conversations, at low it thinks for a few dozen.
        if self.reasoning == REASONING_ON:
            return {"reasoning": {"enabled": True, "effort": REASONING_EFFORT}}
        return {"reasoning": {"enabled": False}}

    def _headers(self):
        h = super()._headers()
        # Optional but recommended by OpenRouter for rankings
        h["HTTP-Referer"] = "https://github.com/sekretarka-bot"
        h["X-Title"] = "Sekretarka IRC bot"
        return h

    def check(self):
        if not self.api_key or "YOUR_" in self.api_key:
            if self.available:
                log.warning("OpenRouter API key missing")
            self.available = False
            return
        super().check()
