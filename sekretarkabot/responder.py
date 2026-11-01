"""Generates the bot's lines with the model and keeps them in character."""
import dataclasses
import logging
import random

from .ai import (CHEEKY_HINT, ENGAGE_INSTRUCTION, ENGAGE_PROMPT, ENGAGE_TOPIC_NOTE,
                 JOKE_HINT, JOKE_REQUEST, MATCH_REMINDER, NEWS_HINT, QUESTION_ENDING, RESULTS_HINT, RESULTS_UNKNOWN,
                 ROLE_REMINDER, STATEMENT_ENDING,
                 SYSTEM_PROMPT, TODAYS_MATCHES_HINT, TODAYS_MATCHES_UNKNOWN,
                 TONED_DOWN_SYSTEM_PROMPT, TOPIC_QUESTION,
                 build_chat, tidy_reply, with_user_note)
from .intents import asks_about_result, asks_about_schedule, asks_for_joke
from .safety import IN_CHARACTER_FALLBACKS, correction_for

log = logging.getLogger("sekretarkabot.responder")

RECENT_OWN_REPLIES = 5  # how many of the bot's last lines a new one must not repeat
EMPTY_RESPONSE_RETRIES = 1  # providers (OpenRouter especially) now and then answer with nothing
QUESTION_CHANCE = 0.4       # share of replies asked to end with a question


@dataclasses.dataclass(frozen=True)
class Draft:
    text: str
    # True when the model kept breaking the rules even after a correction;
    # text is then empty and the caller decides whether to say something safe
    is_rejected: bool = False


@dataclasses.dataclass(frozen=True)
class ChannelTopic:
    """What a channel is about (channels.conf topic), asked about in chance percent of lines."""
    text: str = ""
    chance: int = 0

    def is_drawn(self):
        return bool(self.text) and random.randint(0, 99) < self.chance


NO_TOPIC = ChannelTopic()


@dataclasses.dataclass(frozen=True)
class ReplyChances:
    """Percent (0-100) of replies drawn for a bolder, naughtier remark and for
    an unasked joke (channels.conf cheeky_chance, joke_chance)."""
    cheeky: int = 0
    joke: int = 0

    def draws_cheek(self):
        return random.randint(0, 99) < self.cheeky

    def draws_joke(self):
        return random.randint(0, 99) < self.joke


NO_CHANCES = ReplyChances()


class Responder:
    def __init__(self, reply_guard, call_budget, news, should_ask_question=None):
        """call_budget: SlidingWindowLimiter capping model calls (cost and flood protection);
        news: offers a current headline now and then;
        should_ask_question: decides per reply whether it ends with a question."""
        self.reply_guard = reply_guard
        self.call_budget = call_budget
        self.news = news
        self.should_ask_question = should_ask_question or _draw_question

    def has_budget(self):
        return self.call_budget.allows()

    def reply(self, backend, history, bot_nick, is_toned_down, topic=NO_TOPIC, match="",
              chances=NO_CHANCES):
        """Answer the conversation; is_toned_down drops the flirty persona;
        match: today's match to ask the person about, if any."""
        prompt = TONED_DOWN_SYSTEM_PROMPT if is_toned_down else SYSTEM_PROMPT
        instruction = (self._requested_instruction(_last_line_to_answer(history, bot_nick))
                       or self._reply_instruction(topic, match,
                                                  _drawn_extras(chances, is_toned_down)))
        messages = build_chat(prompt, history, bot_nick, closing_instruction=instruction)
        return self._generate_in_role(messages, backend, bot_nick, history)

    def opener(self, backend, history, bot_nick, target, topic=NO_TOPIC, match=""):
        """A neutral line inviting target into the conversation."""
        messages = build_chat(ENGAGE_PROMPT.format(nick=target), history, bot_nick,
                              closing_instruction=self._opener_instruction(topic, match))
        return self._generate_in_role(messages, backend, bot_nick, history)

    def _requested_instruction(self, line):
        """For a line asking for a result, today's matches or a joke, or "" for any other."""
        if asks_about_result(line):
            return self._results_instruction()
        if asks_about_schedule(line):
            return self._todays_matches_instruction()
        if asks_for_joke(line):
            return f"{ROLE_REMINDER} {JOKE_REQUEST}"
        return ""

    def _results_instruction(self):
        # the answer is the point of such a line, so nothing else is asked for
        results = self.news.recent_results()
        if not results:
            return f"{ROLE_REMINDER} {RESULTS_UNKNOWN}"
        return f"{ROLE_REMINDER} {RESULTS_HINT.format(results='; '.join(results))}"

    def _todays_matches_instruction(self):
        matches = self.news.todays_matches()
        if not matches:
            return f"{ROLE_REMINDER} {TODAYS_MATCHES_UNKNOWN}"
        return f"{ROLE_REMINDER} {TODAYS_MATCHES_HINT.format(matches='; '.join(matches))}"

    def _reply_instruction(self, topic, match, extras):
        # a match reminder or topic question is the whole point of such a
        # line, so nothing else is asked for next to it
        if match:
            return f"{ROLE_REMINDER} {MATCH_REMINDER.format(match=match)}"
        if topic.is_drawn():
            return f"{ROLE_REMINDER} {TOPIC_QUESTION.format(topic=topic.text)}"
        parts = [ROLE_REMINDER]
        headline = self.news.headline_to_mention()
        if headline:
            parts.append(NEWS_HINT.format(headline=headline))
        parts.extend(extras)
        parts.append(QUESTION_ENDING if self.should_ask_question() else STATEMENT_ENDING)
        return " ".join(parts)

    @staticmethod
    def _opener_instruction(topic, match):
        if match:
            return f"{ENGAGE_INSTRUCTION} {MATCH_REMINDER.format(match=match)}"
        if topic.is_drawn():
            return f"{ENGAGE_INSTRUCTION} {ENGAGE_TOPIC_NOTE.format(topic=topic.text)}"
        return ENGAGE_INSTRUCTION

    def fallback_line(self, history, bot_nick):
        """A safe in-character line, preferring one not said recently."""
        recent = set(_own_lines(history, bot_nick))
        fresh = [line for line in IN_CHARACTER_FALLBACKS if line not in recent]
        return random.choice(fresh or IN_CHARACTER_FALLBACKS)

    def _generate_in_role(self, messages, backend, bot_nick, history):
        previous = _own_lines(history, bot_nick)[-RECENT_OWN_REPLIES:]
        text = self._generate(messages, backend, bot_nick)
        problems = self.reply_guard.find_problems(text, previous) if text else []
        if not problems:
            return Draft(text)

        log.warning("%s reply rejected (%s), retrying with a correction: %r",
                    backend.name, _names(problems), text[:120])
        retry = self._generate(with_user_note(messages, correction_for(problems)),
                               backend, bot_nick)
        retry_problems = self.reply_guard.find_problems(retry, previous) if retry else []
        if retry and not retry_problems:
            return Draft(retry)
        log.warning("%s retry rejected too (%s): %r",
                    backend.name, _names(retry_problems) or "empty", retry[:120])
        return Draft("", is_rejected=True)

    def _generate(self, messages, backend, bot_nick):
        """Ask the model, asking again when it answers with nothing."""
        text = self._call_model(messages, backend, bot_nick)
        for _ in range(EMPTY_RESPONSE_RETRIES):
            if text or not self.call_budget.allows():
                break
            log.info("empty %s response, asking again", backend.name)
            text = self._call_model(messages, backend, bot_nick)
        return text

    def _call_model(self, messages, backend, bot_nick):
        if not self.call_budget.allows():
            log.warning("model call budget exhausted, skipping %s call", backend.name)
            return ""
        self.call_budget.record()
        return tidy_reply(backend.generate(messages), bot_nick)


def _draw_question():
    return random.random() < QUESTION_CHANCE


def _drawn_extras(chances, is_toned_down):
    """Hints drawn for this reply; never a naughty one with a minor around."""
    extras = []
    if not is_toned_down and chances.draws_cheek():
        extras.append(CHEEKY_HINT)
    if chances.draws_joke():
        extras.append(JOKE_HINT)
    return extras


def _last_line_to_answer(history, bot_nick):
    others = [text for nick, text in history if nick.lower() != bot_nick.lower()]
    return others[-1] if others else ""


def _own_lines(history, bot_nick):
    return [text for nick, text in history if nick.lower() == bot_nick.lower()]


def _names(problems):
    return ", ".join(problem.value for problem in problems)
