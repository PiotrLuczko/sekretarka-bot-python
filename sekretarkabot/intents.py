"""What a line asks the bot for, when it needs more than the usual reply."""
import re

from .text import normalize_for_matching

# Patterns are matched against normalize_for_matching text (ASCII, lower case).
# "jaki był wynik?", "kto wygrał?", "jak poszło Skrze?", "wygrała Legia?"
RESULT_QUESTION_RE = re.compile(
    r"\b(wynik\w*|rezultat\w*|kto\s+(wygral|przegral|zwyciezyl|lepszy)\w*"
    r"|jak\s+(poszlo|zagral\w*|sie\s+skonczyl\w*)|ile\s+(bylo|strzelil\w*)"
    r"|(wygral|przegral|zremisowal)\w*\s.*\?)")

# "opowiedz dowcip", "znasz jakiś kawał?", "rzuć suchara", "rozśmiesz mnie";
# "kawał" is spelled out, so "daj kawałek ciasta" is not a request for one
JOKE_REQUEST_RE = re.compile(
    r"\b(powiedz|opowiedz|rzuc|sypnij|dawaj|daj|znasz|masz|poprosze)\b.{0,25}"
    r"\b(dowcip\w*|kawal|kawala|kawaly|kawalu|kawalow|zart\w*|suchar\w*)\b"
    r"|\brozsmiesz\s+mnie\b")


def asks_about_result(text):
    """True for a question about how a match ended."""
    return bool(RESULT_QUESTION_RE.search(normalize_for_matching(text)))


def asks_for_joke(text):
    return bool(JOKE_REQUEST_RE.search(normalize_for_matching(text)))
