import json
import logging

from .base import ChatBackend

log = logging.getLogger("sekretarkabot.ai.llamacpp")

DEFAULT_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "gemma-4-e4b"


class LlamaCppBackend(ChatBackend):
    """Local llama.cpp server (`llama serve`), OpenAI-compatible /v1 API."""

    name = "llamacpp"

    def __init__(self, model=DEFAULT_MODEL, base_url=DEFAULT_URL,
                 temperature=0.7, max_tokens=200):
        super().__init__(base_url, model, api_key="",
                         temperature=temperature, max_tokens=max_tokens)

    def _on_healthy(self, health_body):
        # A local server usually serves a single model; if the configured id
        # is not among them, use the first one instead of failing every request.
        served = _served_model_ids(health_body)
        if served and self.model not in served:
            log.warning("%s serves models %s, not '%s' - using '%s'",
                        self.name, served, self.model, served[0])
            self.model = served[0]


def _served_model_ids(models_body):
    try:
        return [m.get("id", "") for m in json.loads(models_body).get("data", [])]
    except (ValueError, AttributeError):
        log.warning("unexpected /models response: %r", models_body[:200])
        return []
