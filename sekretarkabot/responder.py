"""Generates the bot's lines with the model and keeps them in character."""
import dataclasses
import logging
import random
import re

from .ai import (CHEEKY_HINT, ENGAGE_INSTRUCTION, ENGAGE_PROMPT, ENGAGE_TOPIC_NOTE, GENDER_NOTE,
                 JOKE_HINT, JOKE_REQUEST, MATCH_REMINDER, NEWS_HINT, PROPS_REST_NOTE,
                 QUESTION_ENDING, RESULTS_HINT, RESULTS_UNKNOWN, ROLE_REMINDER, STATEMENT_ENDING,
                 SCHEDULE_HINT, SCHEDULE_UNKNOWN, SYSTEM_PROMPT,
                 TONED_DOWN_SYSTEM_PROMPT, TOPIC_QUESTION,
                 build_chat, tidy_reply, with_user_note)
from .fixtures import result_lines, schedule_lines, today_in_words
from .intents import asks_about_result, asks_about_schedule, asks_for_joke
from .safety import IN_CHARACTER_FALLBACKS, correction_for
from .text import normalize_for_matching

log = logging.getLogger("sekretarkabot.responder")

RECENT_OWN_REPLIES = 5  # how many of the bot's last lines a new one must not repeat
EMPTY_RESPONSE_RETRIES = 1  # providers (OpenRouter especially) now and then answer with nothing
QUESTION_CHANCE = 0.4       # share of replies asked to end with a question
PROPS_WINDOW = 3            # the bot's last lines checked for its office props...
PROPS_LIMIT = 2             # ...and how many of them may mention one before a rest
# matched against normalize_for_matching text; "kawał" (a joke) is not coffee
PROPS_RE = re.compile(r"\b(kaw(a|y|e|ie|ka|ke|ki|ce|usi\w*|ow\w*)|espresso|ekspres\w*"
                      r"|herbat\w*|kalendarz\w*|filizan\w*|dlugopis\w*)\b")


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
    def __init__(self, reply_guard, call_budget, news, fixtures, genders, should_ask_question=None):
        """call_budget: SlidingWindowLimiter capping model calls (cost and flood protection);
        news: offers a current headline now and then, today's match announcements
        and scores from news leads; fixtures: league schedules and results;
        genders: GenderBook with what people said they are;
        should_ask_question: decides per reply whether it ends with a question."""
        self.reply_guard = reply_guard
        self.call_budget = call_budget
        self.news = news
        self.fixtures = fixtures
        self.genders = genders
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
        if _leans_on_props(_own_lines(history, bot_nick)):
            instruction = f"{instruction} {PROPS_REST_NOTE}"
        instruction += self._gender_note(_other_nicks(history, bot_nick))
        messages = build_chat(prompt, history, bot_nick, closing_instruction=instruction)
        return self._generate_in_role(messages, backend, bot_nick, history)

    def opener(self, backend, history, bot_nick, target, topic=NO_TOPIC, match=""):
        """A neutral line inviting target into the conversation."""
        instruction = self._opener_instruction(topic, match) + self._gender_note([target])
        messages = build_chat(ENGAGE_PROMPT.format(nick=target), history, bot_nick,
                              closing_instruction=instruction)
        return self._generate_in_role(messages, backend, bot_nick, history)

    def _gender_note(self, nicks):
        """" (Płeć rozmówców...)" for the people with a known gender, else ""."""
        people = self.genders.describe(nicks)
        return f" {GENDER_NOTE.format(people=people)}" if people else ""

    def _requested_instruction(self, line):
        """For a line asking for a result, the schedule or a joke, or "" for any other."""
        if asks_about_result(line):
            return self._results_instruction(line)
        if asks_about_schedule(line):
            return self._schedule_instruction(line)
        if asks_for_joke(line):
            return f"{ROLE_REMINDER} {JOKE_REQUEST}"
        return ""

    def _results_instruction(self, question):
        # the answer is the point of such a line, so nothing else is asked for
        results = result_lines(self.fixtures.results(), self.news.recent_results(), question)
        if not results:
            return f"{ROLE_REMINDER} {RESULTS_UNKNOWN}"
        return f"{ROLE_REMINDER} {RESULTS_HINT.format(results='; '.join(results))}"

    def _schedule_instruction(self, question):
        matches = schedule_lines(self.fixtures.schedule(), self.news.todays_matches(), question)
        if not matches:
            return f"{ROLE_REMINDER} {SCHEDULE_UNKNOWN}"
        hint = SCHEDULE_HINT.format(today=today_in_words(self.fixtures.now()),
                                    matches="; ".join(matches))
        return f"{ROLE_REMINDER} {hint}"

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


def _leans_on_props(own_lines):
    recent = own_lines[-PROPS_WINDOW:]
    mentions = sum(1 for line in recent if PROPS_RE.search(normalize_for_matching(line)))
    return mentions >= PROPS_LIMIT


def _last_line_to_answer(history, bot_nick):
    others = [text for nick, text in history if nick.lower() != bot_nick.lower()]
    return others[-1] if others else ""


def _other_nicks(history, bot_nick):
    """Everyone the bot is talking with, the latest speaker first."""
    return [nick for nick, _ in reversed(history) if nick.lower() != bot_nick.lower()]


def _own_lines(history, bot_nick):
    return [text for nick, text in history if nick.lower() == bot_nick.lower()]


def _names(problems):
    return ", ".join(problem.value for problem in problems)
