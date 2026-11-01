"""Test doubles shared by the test modules."""
import datetime
import threading

from sekretarkabot.ai import AIBackend
from sekretarkabot.fixtures import LEAGUE_TIMEZONE


class ScriptedBackend(AIBackend):
    """Stands in for the model at the network boundary: answers from a script
    (the last answer repeats) and records every request."""

    name = "fake"

    def __init__(self, *answers):
        super().__init__()
        self.available = True
        self.answers = list(answers) or [""]
        self.requests = []

    def check(self):
        pass

    def generate(self, messages):
        self.requests.append(messages)
        index = min(len(self.requests), len(self.answers)) - 1
        return self.answers[index]

    @property
    def last_system_prompt(self):
        return self.requests[-1][0]["content"]

    @property
    def last_user_turn(self):
        return self.requests[-1][-1]["content"]


class GatedBackend(ScriptedBackend):
    """A ScriptedBackend whose first answer waits until the test opens the gate,
    so a test can act while a reply is being written."""

    def __init__(self, *answers, timeout=5):
        super().__init__(*answers)
        self.writing = threading.Event()
        self.gate = threading.Event()
        self.timeout = timeout

    def generate(self, messages):
        if not self.writing.is_set():
            self.writing.set()
            self.gate.wait(self.timeout)
        return super().generate(messages)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class FixedFixtures:
    """Offers the same schedule and results (Fixture lists) every time, on a fixed day."""

    def __init__(self, schedule=(), results=(), now=None):
        self.upcoming = list(schedule)
        self.finished = list(results)
        self.moment = now or datetime.datetime(2026, 11, 1, 12, 0, tzinfo=LEAGUE_TIMEZONE)

    def refresh(self):
        pass

    def now(self):
        return self.moment

    def schedule(self):
        return self.upcoming

    def results(self):
        return self.finished


class FixedNews:
    """Offers the same headline, today's matches and results (or none) every time."""

    def __init__(self, headline="", matches=(), results=()):
        self.headline = headline
        self.matches = list(matches)
        self.results = list(results)

    def refresh(self):
        pass

    def headline_to_mention(self):
        return self.headline

    def todays_match(self):
        return self.matches[0] if self.matches else ""

    def todays_matches(self):
        return self.matches

    def recent_results(self):
        return self.results
