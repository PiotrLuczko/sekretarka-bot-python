"""What a line asks the bot for, when it needs more than the usual reply."""
import re

from .text import normalize_for_matching

# Patterns are matched against normalize_for_matching text (ASCII, lower case).
# "jaki był wynik?", "kto wygrał?", "jak poszło Skrze?", "wygrała Legia?";
# the noun's endings are spelled out, as "z ustaleń wynika, że..." is no question
RESULT_QUESTION_RE = re.compile(
    r"\b(wynik(i|u|ow|om|ach|ami|iem)?\b|rezultat\w*|kto\s+(wygral|przegral|zwyciezyl|lepszy)\w*"
    r"|jak\s+(poszlo|zagral\w*|sie\s+skonczyl\w*)|ile\s+(bylo|strzelil\w*)"
    r"|(wygral|przegral|zremisowal)\w*\s.*\?)")

# "jakie są dziś mecze?", "jaki mecz?", "kto dziś gra?", "o której gra Skra?",
# "kiedy gra Legia?", "jest dziś jakiś mecz?"; "idę na jakiś mecz" is not one
SCHEDULE_QUESTION_RE = re.compile(
    r"\bjaki(e)?\s+((sa|beda|jest|bedzie|dzis|dzisiaj|jutro)\s+)*mecz\w*"
    r"|\bkto\s+((dzis|dzisiaj|jutro|teraz)\s+)?(gra|graja|zagra|zagraja)\b"
    r"|\bo\s+ktorej\s+(jest|bedzie|gra\w*|zagra\w*|zaczyna\w*|mecz\w*)"
    r"|\bkiedy\s+((gra|graja|zagra|zagraja)\b|(jest|bedzie)\s+mecz)"
    r"|\b(jest|sa|bedzie|beda)\s+((dzis|dzisiaj|jutro)\s+)?((jakis|jakies)\s+)?mecz\w*[^?]*\?")

# "hahaha", "xD", "ok", "aha": a reaction that needs no answer; "tak" and
# "nie" are left out, as they often answer the bot's own question
REACTION_WORD_RE = re.compile(r"a?(ha|he|hi)+h?|x+d+|lol+|ok(ej|ay)?|aha+|mhm+|hm+|spoko|no+")
# ":D", ";p", ":-)" - dropped before the words are read, or ":D" leaves a "d"
EMOTICON_RE = re.compile(r"[:;=8]-?[a-z()\[\]/\\|*3]+")
# "ten bot to dramat jest": said about the bot to the others, not to it
ABOUT_THE_BOT_RE = re.compile(r"\b(ten|ta|tego|tej|temu|tym|ze|z)\s+bot\w*")
# "opisz swój avatar", "jak wyglądasz": no question mark needed, and a reply
# about the bot's looks is no place for a question about the channel's topic
BOTS_LOOKS_RE = re.compile(r"\b(a[vw]atar\w*|wygladasz|opisz\s+(sie|siebie|swoj\w*))\b")

# "opowiedz dowcip", "znasz jakiś kawał?", "rzuć suchara", "rozśmiesz mnie";
# "kawał" is spelled out, so "daj kawałek ciasta" is not a request for one
JOKE_REQUEST_RE = re.compile(
    r"\b(powiedz|opowiedz|rzuc|sypnij|dawaj|daj|znasz|masz|poprosze)\b.{0,25}"
    r"\b(dowcip\w*|kawal|kawala|kawaly|kawalu|kawalow|zart\w*|suchar\w*)\b"
    r"|\brozsmiesz\s+mnie\b")


def is_bare_reaction(text):
    """True for laughter, an emoticon or a bare "ok" with no question in it."""
    if "?" in text:
        return False
    words = re.findall(r"\w+", EMOTICON_RE.sub(" ", normalize_for_matching(text)))
    return all(REACTION_WORD_RE.fullmatch(word) for word in words)


def speaks_of_the_bot(text):
    """True for a line about the bot in the third person ("ten bot...")."""
    return bool(ABOUT_THE_BOT_RE.search(normalize_for_matching(text)))


def speaks_of_the_bots_looks(text):
    """True for a line about how the bot looks ("opisz swój avatar")."""
    return bool(BOTS_LOOKS_RE.search(normalize_for_matching(text)))


def asks_about_result(text):
    """True for a question about how a match ended."""
    return bool(RESULT_QUESTION_RE.search(normalize_for_matching(text)))


def asks_about_schedule(text):
    """True for a question about which matches are on (today)."""
    return bool(SCHEDULE_QUESTION_RE.search(normalize_for_matching(text)))


def asks_for_joke(text):
    return bool(JOKE_REQUEST_RE.search(normalize_for_matching(text)))
