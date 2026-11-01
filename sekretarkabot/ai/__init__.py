from .base import AIBackend, ChatBackend
from .conversation import (build_chat, first_sentences, tidy_reply, with_user_note,
                           without_closing_question)
from .llamacpp import LlamaCppBackend
from .openrouter import OpenRouterBackend
from .prompts import (ALL_PROMPTS, CHEEKY_HINT, ENGAGE_INSTRUCTION, ENGAGE_PROMPT, GENDER_NOTE,
                      ENGAGE_TOPIC_NOTE, JOKE_HINT, JOKE_REQUEST, MATCH_REMINDER, NEWS_HINT,
                      PROPS_REST_NOTE, QUESTION_ENDING,
                      RESULTS_HINT, RESULTS_UNKNOWN, ROLE_REMINDER,
                      SCHEDULE_HINT, SCHEDULE_UNKNOWN, STATEMENT_ENDING, SYSTEM_PROMPT,
                      TONED_DOWN_SYSTEM_PROMPT, TOPIC_QUESTION)

__all__ = [
    "AIBackend",
    "ChatBackend",
    "ALL_PROMPTS",
    "SYSTEM_PROMPT",
    "TONED_DOWN_SYSTEM_PROMPT",
    "ROLE_REMINDER",
    "NEWS_HINT",
    "PROPS_REST_NOTE",
    "GENDER_NOTE",
    "TOPIC_QUESTION",
    "ENGAGE_TOPIC_NOTE",
    "MATCH_REMINDER",
    "CHEEKY_HINT",
    "RESULTS_HINT",
    "RESULTS_UNKNOWN",
    "SCHEDULE_HINT",
    "SCHEDULE_UNKNOWN",
    "JOKE_REQUEST",
    "JOKE_HINT",
    "QUESTION_ENDING",
    "STATEMENT_ENDING",
    "ENGAGE_PROMPT",
    "ENGAGE_INSTRUCTION",
    "build_chat",
    "first_sentences",
    "without_closing_question",
    "tidy_reply",
    "with_user_note",
    "OpenRouterBackend",
    "LlamaCppBackend",
]
