import json
import logging

from .conversation import drop_unfinished_sentence
from .http import http_json

log = logging.getLogger("sekretarkabot.ai")

TOKEN_LIMIT_REACHED = "length"      # finish_reason of a reply cut by max_tokens


class AIBackend:
    name = "base"

    def __init__(self):
        self.available = False
        self.model = ""

    def check(self):
        raise NotImplementedError

    def generate(self, messages):
        """Return AI-generated text or empty string. messages: list of {role, content}."""
        raise NotImplementedError


class ChatBackend(AIBackend):
    """Generic OpenAI-compatible /v1/chat/completions backend.

    Works for OpenRouter, llama.cpp server (`llama serve`), Ollama-style
    OpenAI endpoints, etc.
    """

    chat_path = "/chat/completions"
    health_path = "/models"
    presence_penalty = 0.3  # lekko ogranicza powtarzanie się w dłuższych rozmowach

    def __init__(self, base_url, model, api_key="", temperature=0.7, max_tokens=200):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens

    def _headers(self):
        h = {}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    @property
    def chat_url(self):
        return self.base_url + self.chat_path

    def check(self):
        code, body = http_json(self.base_url + self.health_path, method="GET",
                               headers=self._headers(), timeout=5)
        was_available = self.available
        self.available = code == 200
        if self.available:
            self._on_healthy(body)
            if not was_available:
                log.info("%s is UP (model=%s)", self.name, self.model)
        elif was_available:
            log.warning("%s is DOWN (code=%s)", self.name, code)

    def _on_healthy(self, health_body):
        """Hook for backends that learn something from the health response."""

    def generate(self, messages):
        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "presence_penalty": self.presence_penalty,
            **self._request_options(),
        }
        code, data = http_json(self.chat_url, body=body,
                               headers=self._headers(), timeout=90)
        if code != 200:
            log.warning("%s HTTP %s: %s", self.name, code,
                        data[:200] if isinstance(data, str) else data)
            return ""
        try:
            choice = json.loads(data)["choices"][0]
            return self._complete_reply(choice)
        except (ValueError, KeyError, IndexError, TypeError) as e:
            log.error("%s parse error: %s", self.name, e)
        return ""

    def _request_options(self):
        """Hook for backends that send extra fields with every chat request."""
        return {}

    def _complete_reply(self, choice):
        content = (choice["message"]["content"] or "").strip()
        if choice.get("finish_reason") != TOKEN_LIMIT_REACHED:
            return content
        log.info("%s reply cut by max_tokens=%d, keeping full sentences: %r",
                 self.name, self.max_tokens, content)
        return drop_unfinished_sentence(content)
