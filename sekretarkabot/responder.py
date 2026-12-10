"""Generates the bot's lines with the model and keeps them in character."""
import dataclasses
import enum
import logging
import random
import re

from .ai import (ADDRESSEE_NOTE, ANSWER_HINT, CHASTE_NOTE, CHEEKY_HINT, JOIN_THREAD_HINT, ENGAGE_INSTRUCTION, ENGAGE_PROMPT, ENGAGE_TOPIC_NOTE, GENDER_NOTE,
                 JOKE_HINT, JOKE_REQUEST, MATCH_REMINDER, NEWS_HINT, PROPS_REST_NOTE,
                 QUESTION_ENDING, RESULTS_HINT, RESULTS_UNKNOWN, ROLE_REMINDER, STATEMENT_ENDING,
                 SCHEDULE_HINT, SCHEDULE_UNKNOWN, SYSTEM_PROMPT,
                 TONED_DOWN_SYSTEM_PROMPT, TOPIC_QUESTION, UNRAISED_TOPIC_CORRECTION,
                 build_chat, first_sentences, tidy_reply, with_user_note,
                 without_closing_question)
from .fixtures import result_lines, schedule_lines, today_in_words
from .intents import asks_about_result, asks_about_schedule, asks_for_joke, speaks_of_the_bots_looks
from .safety import IN_CHARACTER_FALLBACKS, correction_for
from .text import normalize_for_matching
from .touchy_topics import TouchyTopic, touchy_topics_in, touchy_topics_in_lines, unraised_topics_in

log = logging.getLogger("sekretarkabot.responder")

RECENT_OWN_REPLIES = 5  # how many of the bot's last lines a new one must not repeat
EMPTY_RESPONSE_RETRIES = 1  # providers (OpenRouter especially) now and then answer with nothing
QUESTION_CHANCE = 0.25      # share of replies asked to end with a question
# The prompt asks for one sentence, two at most, but models write three or
# four (a median of 227 characters on #religie), so longer replies are cut.
MAX_REPLY_SENTENCES = 2
PROPS_WINDOW = 3            # the bot's last lines checked for its office props...
# ...and how many of them may mention one before a rest: at 2 of 3, two in
# five lines on #religie still brought up coffee
PROPS_LIMIT = 1
# matched against normalize_for_matching text; "kawał" (a joke) is not coffee
PROPS_RE = re.compile(r"\b(kaw(a|y|e|ie|ka|ke|ki|ce|usi\w*|ow\w*)|espresso|ekspres\w*"
                      r"|herbat\w*|kalendarz\w*|filizan\w*|dlugopis\w*)\b")


# Polish inflects word endings: "polityka" is also "polityce" and "polityczny",
# so a topic word is looked for without its last letters
TOPIC_ENDING_LENGTH = 2
MIN_TOPIC_STEM = 4          # shorter stems ("wia", "i") would match unrelated words
# how many of the others' latest lines count as the running conversation
# when deciding whether someone raised politics or religion
RAISED_TOPIC_LOOKBACK = 10


class Ending(enum.Enum):
    """How a reply was asked to end, so it can be held to it."""
    QUESTION = "question"
    STATEMENT = "statement"
    FREE = "free"           # answers, reminders and topic questions decide for themselves


class Prompting(enum.Enum):
    """Whether someone spoke to the bot or it butts in on its own."""
    ADDRESSED = "addressed"
    UNPROMPTED = "unprompted"


@dataclasses.dataclass(frozen=True)
class Draft:
    text: str
    # True when the model kept breaking the rules even after a correction;
    # text is then empty and the caller decides whether to say something safe
    is_rejected: bool = False
    # what the model was asked for beyond ROLE_REMINDER (news, a match, a
    # bolder remark...), so the log can say why the bot wrote what it wrote
    hints: str = ""


@dataclasses.dataclass(frozen=True)
class ChannelTopic:
    """What a channel is about (channels.conf topic), asked about in chance percent of lines."""
    text: str = ""
    chance: int = 0

    def is_drawn(self):
        return bool(self.text) and random.randint(0, 99) < self.chance

    def is_mentioned_in(self, line):
        """True when line uses a word of the topic, in any of its Polish forms."""
        normalized = normalize_for_matching(line)
        return any(re.search(rf"\b{re.escape(stem)}", normalized) for stem in self._stems())

    def _stems(self):
        words = re.findall(r"\w+", normalize_for_matching(self.text))
        return [_stem_of(word) for word in words if len(word) >= MIN_TOPIC_STEM]


NO_TOPIC = ChannelTopic()


@dataclasses.dataclass(frozen=True)
class ReplyChances:
    """Percent (0-100) of replies drawn for a bolder, naughtier remark and for
    an unasked joke (channels.conf cheeky_chance, joke_chance)."""
    cheeky: int = 0
    joke: int = 0

    def rules_out_cheek(self):
        return self.cheeky <= 0

    def draws_cheek(self):
        return random.randint(0, 99) < self.cheeky

    def draws_joke(self):
        return random.randint(0, 99) < self.joke


NO_CHANCES = ReplyChances()
NO_LINE = ("", "")  # (nick, text) when nobody has written since the bot last spoke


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
              chances=NO_CHANCES, prompting=Prompting.ADDRESSED):
        """Answer the conversation; is_toned_down drops the flirty persona;
        match: today's match to ask the person about, if any."""
        prompt = TONED_DOWN_SYSTEM_PROMPT if is_toned_down else SYSTEM_PROMPT
        unanswered = unanswered_lines(history, bot_nick)
        latest = unanswered[-1] if unanswered else NO_LINE
        # lines the people on the channel wrote to each other ask the bot for
        # nothing: on 9.11 a pasted article got a list of match results in reply
        requests = [text for _, text in unanswered] if prompting is Prompting.ADDRESSED else []
        raised = _raised_topics(history, bot_nick, topic)
        instruction, ending = self._requested_instruction(requests), Ending.FREE
        if not instruction:
            ending = self._ending_for(_own_lines(history, bot_nick))
            extras = _drawn_extras(chances, is_toned_down)
            if prompting is Prompting.UNPROMPTED:
                instruction = _with_ending([ROLE_REMINDER, JOIN_THREAD_HINT, *extras], ending)
            else:
                instruction, ending = self._reply_instruction(topic, match, extras, latest, ending, raised)
        addressee, _ = latest
        if prompting is Prompting.ADDRESSED and addressee:
            instruction = f"{ADDRESSEE_NOTE.format(nick=addressee)} {instruction}"
        if _leans_on_props(_own_lines(history, bot_nick)):
            instruction = f"{instruction} {PROPS_REST_NOTE}"
        instruction += self._gender_note(_other_nicks(history, bot_nick))
        messages = build_chat(prompt, history, bot_nick, closing_instruction=instruction)
        draft = self._kept_to_raised_topics(messages, backend, bot_nick, history, ending, raised)
        return dataclasses.replace(draft, hints=_hints_in(instruction))

    def _kept_to_raised_topics(self, messages, backend, bot_nick, history, ending, raised):
        """A draft that brings up no politics or religion beyond raised, asked
        for again once when the first one does; rejected when the retry does too."""
        draft = _held_to(self._generate_in_role(messages, backend, bot_nick, history), ending)
        unraised = unraised_topics_in(draft.text, raised)
        if not unraised:
            return draft
        log.warning("%s reply brings up %s nobody raised, retrying: %r",
                    backend.name, _topic_names(unraised), draft.text[:120])
        retry_messages = with_user_note(messages, UNRAISED_TOPIC_CORRECTION)
        retry = _held_to(self._generate_in_role(retry_messages, backend, bot_nick, history), ending)
        if unraised_topics_in(retry.text, raised):
            log.warning("%s retry brings them up too: %r", backend.name, retry.text[:120])
            return Draft("", is_rejected=True)
        return retry

    def _ending_for(self, own_lines):
        # two questions in a row sound like an interrogation
        if own_lines and own_lines[-1].rstrip().endswith("?"):
            return Ending.STATEMENT
        return Ending.QUESTION if self.should_ask_question() else Ending.STATEMENT

    def opener(self, backend, history, bot_nick, target, topic=NO_TOPIC, match=""):
        """A neutral line inviting target into the conversation; politics and
        religion only in a conversation about them or on a channel devoted to
        them, a tragedy never."""
        instruction, is_topic_drawn = self._opener_instruction(topic, match)
        instruction += self._gender_note([target])
        messages = build_chat(ENGAGE_PROMPT.format(nick=target), history, bot_nick,
                              closing_instruction=instruction)
        draft = _held_to(self._generate_in_role(messages, backend, bot_nick, history), Ending.FREE)
        raised = _raised_topics(history, bot_nick, topic if is_topic_drawn else NO_TOPIC)
        draft = _opener_kept_off_touchy_topics(draft, raised)
        return dataclasses.replace(draft, hints=_hints_in(instruction))

    def _gender_note(self, nicks):
        """" (Płeć rozmówców...)" for the people with a known gender, else ""."""
        people = self.genders.describe(nicks)
        return f" {GENDER_NOTE.format(people=people)}" if people else ""

    def _requested_instruction(self, lines):
        """For the latest of lines asking for a result, the schedule or a joke,
        or "" when none does. All lines since the bot last spoke count: a
        question followed by "(Sekretarka miażdży system)" is still waiting."""
        for line in reversed(lines):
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

    def _reply_instruction(self, topic, match, extras, latest, ending, raised):
        """The instruction and the ending it asks for; latest: the (nick, text)
        answered; raised: the politics or religion the conversation is about."""
        asker, line = latest
        # someone who asked the bot something wants an answer, not a match, the
        # channel topic or the news ("potrafisz dowcipkować?" got a question about
        # faith, "wolisz kawę?" a volleyball headline)
        if _is_question(line) or speaks_of_the_bots_looks(line):
            return _with_ending([ROLE_REMINDER, ANSWER_HINT.format(nick=asker), *extras], ending), ending
        # a match reminder or topic question is the whole point of such a
        # line, so nothing else is asked for next to it
        if match:
            return f"{ROLE_REMINDER} {MATCH_REMINDER.format(match=match)}", Ending.FREE
        # "Sekretarka hej" got a question about faith out of nowhere
        if topic.is_mentioned_in(line) and topic.is_drawn():
            return f"{ROLE_REMINDER} {TOPIC_QUESTION.format(topic=topic.text)}", Ending.FREE
        parts = [ROLE_REMINDER]
        headline = self.news.headline_to_mention()
        if headline and not unraised_topics_in(headline, raised):
            parts.append(NEWS_HINT.format(headline=headline))
        return _with_ending(parts + extras, ending), ending

    @staticmethod
    def _opener_instruction(topic, match):
        """The instruction, and whether it asks about the channel's topic."""
        if match:
            return f"{ENGAGE_INSTRUCTION} {MATCH_REMINDER.format(match=match)}", False
        if topic.is_drawn():
            return f"{ENGAGE_INSTRUCTION} {ENGAGE_TOPIC_NOTE.format(topic=topic.text)}", True
        return ENGAGE_INSTRUCTION, False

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


def _held_to(draft, ending):
    """The draft cut to MAX_REPLY_SENTENCES, without the question the model
    added anyway when told to end without one."""
    if not draft.text:
        return draft
    text = draft.text
    if ending is Ending.STATEMENT:
        text = without_closing_question(text)
    return dataclasses.replace(draft, text=first_sentences(text, MAX_REPLY_SENTENCES))


def _raised_topics(history, bot_nick, topic):
    """The touchy topics of the others' latest lines and of the channel's
    topic, which the bot may then speak of."""
    others = [text for nick, text in history if nick.lower() != bot_nick.lower()]
    return touchy_topics_in_lines(others[-RAISED_TOPIC_LOOKBACK:]) | touchy_topics_in(topic.text)


def _opener_kept_off_touchy_topics(draft, raised):
    """The draft, or a rejected one when it brings up a tragedy, or politics or
    religion nobody raised: on 7.12 an opener asked Alisha about "całe
    zamieszanie wokół religii". Nobody waits for an opener, so no retry."""
    touched = unraised_topics_in(draft.text, raised) | (touchy_topics_in(draft.text) & {TouchyTopic.TRAGEDY})
    if not touched:
        return draft
    log.warning("opener rejected (touches on %s): %r", _topic_names(touched), draft.text[:120])
    return Draft("", is_rejected=True)


def _topic_names(topics):
    return ", ".join(sorted(topic.value for topic in topics))


def _hints_in(instruction):
    return instruction.replace(ROLE_REMINDER, "").strip()


def _with_ending(parts, ending):
    ending_part = QUESTION_ENDING if ending is Ending.QUESTION else STATEMENT_ENDING
    return " ".join([*parts, ending_part])


def _stem_of(word):
    return word[:max(MIN_TOPIC_STEM, len(word) - TOPIC_ENDING_LENGTH)]


def _is_question(line):
    return "?" in line


def _draw_question():
    return random.random() < QUESTION_CHANCE


def _drawn_extras(chances, is_toned_down):
    """Hints drawn for this reply; never a naughty one with a minor around,
    whose persona is chaste already."""
    extras = []
    if not is_toned_down:
        extras.extend(_cheek_hints(chances))
    if chances.draws_joke():
        extras.append(JOKE_HINT)
    return extras


def _cheek_hints(chances):
    if chances.rules_out_cheek():
        return [CHASTE_NOTE]
    return [CHEEKY_HINT] if chances.draws_cheek() else []


def _leans_on_props(own_lines):
    recent = own_lines[-PROPS_WINDOW:]
    mentions = sum(1 for line in recent if PROPS_RE.search(normalize_for_matching(line)))
    return mentions >= PROPS_LIMIT


def unanswered_lines(history, bot_nick):
    """(nick, text) of everyone else since the bot last spoke, oldest first."""
    lines = []
    for nick, text in reversed(history):
        if nick.lower() == bot_nick.lower():
            break
        lines.append((nick, text))
    return lines[::-1]


def _other_nicks(history, bot_nick):
    """Everyone the bot is talking with, the latest speaker first."""
    return [nick for nick, _ in reversed(history) if nick.lower() != bot_nick.lower()]


def _own_lines(history, bot_nick):
    return [text for nick, text in history if nick.lower() == bot_nick.lower()]


def _names(problems):
    return ", ".join(problem.value for problem in problems)
