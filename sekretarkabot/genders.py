"""Who said they are a man or a woman, remembered across restarts.

Polish marks gender in nearly every sentence addressed to someone, and the
model guesses it from the nick: "PEPSISEXIBOMBA" kept being "droga pepsi" even
after saying "nie jestem kobietą". Only what people say about themselves
counts; past-tense endings ("załatwiłem") are not used, because "-łem" is just
as often a noun ("kanałem", "stołem")."""
import enum
import json
import logging
import os
import re
import threading

from .text import normalize_for_matching

log = logging.getLogger("sekretarkabot.genders")


class Gender(enum.Enum):
    MALE = "m"
    FEMALE = "f"
    UNKNOWN = "?"


# Patterns are matched against normalize_for_matching text (ASCII, lower case).
_MAN = r"(facet\w*|mezczyzn\w*|chlopak\w*|chlop(em)?|gosciem|kolesiem|panem)\b"
_WOMAN = r"(kobiet\w*|dziewczyn\w*|babk\w*|babeczk\w*|laska|laseczk\w*|pania)\b"
# an adjective may stand in between ("jestem prawdziwym facetem", "jestem dorosła kobietą"),
# a preposition may not ("jestem z facetem" says nothing about the speaker)
_MAN_ADJECTIVE = r"(\w+(ym|im)\s+)?"
_WOMAN_ADJECTIVE = r"(\w+a\s+)?"
_AFFIRMED = r"(?<!nie )\bjestem\s+"
_DENIED = r"\bnie\s+jestem\s+(zadn\w*\s+)?"

MALE_RE = re.compile(rf"{_AFFIRMED}{_MAN_ADJECTIVE}{_MAN}|{_DENIED}{_WOMAN_ADJECTIVE}{_WOMAN}")
FEMALE_RE = re.compile(rf"{_AFFIRMED}{_WOMAN_ADJECTIVE}{_WOMAN}|{_DENIED}{_MAN_ADJECTIVE}{_MAN}")

DESCRIPTIONS = {Gender.MALE: "mężczyzna", Gender.FEMALE: "kobieta"}


def declared_gender(text):
    """The gender the speaker gives for themselves in text, or UNKNOWN (also when it says both)."""
    normalized = normalize_for_matching(text)
    is_male, is_female = bool(MALE_RE.search(normalized)), bool(FEMALE_RE.search(normalized))
    if is_male == is_female:
        return Gender.UNKNOWN
    return Gender.MALE if is_male else Gender.FEMALE


class GenderBook:
    """Declared genders by nick, kept in a JSON file (None = memory only)."""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.Lock()
        self.by_nick = self._load()

    def remember(self, nick, gender):
        with self.lock:
            if self.by_nick.get(nick.lower()) is gender:
                return
            self.by_nick[nick.lower()] = gender
            self._save()

    def renamed(self, old_nick, new_nick):
        """The gender follows the person, not the nick."""
        with self.lock:
            gender = self.by_nick.get(old_nick.lower())
            if gender and self.by_nick.get(new_nick.lower()) is not gender:
                self.by_nick[new_nick.lower()] = gender
                self._save()

    def of(self, nick):
        with self.lock:
            return self.by_nick.get(nick.lower(), Gender.UNKNOWN)

    def describe(self, nicks):
        """"PEPSISEXIBOMBA - mężczyzna; Pola - kobieta" for the nicks with a known gender, in order."""
        known = []
        for nick in dict.fromkeys(nicks):
            gender = self.of(nick)
            if gender is not Gender.UNKNOWN:
                known.append(f"{nick} - {DESCRIPTIONS[gender]}")
        return "; ".join(known)

    def _load(self):
        if not self.path or not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                stored = json.load(f)
            return {nick: Gender(value) for nick, value in stored.items()}
        except (OSError, ValueError, AttributeError) as error:
            log.warning("ignoring unreadable genders file %s: %s", self.path, error)
            return {}

    def _save(self):
        if not self.path:
            return
        # written to a temporary file first, so a crash never leaves half a file
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as f:
                json.dump({nick: gender.value for nick, gender in self.by_nick.items()},
                          f, ensure_ascii=False, indent=1)
            os.replace(temporary, self.path)
        except OSError as error:
            log.warning("could not save genders file %s: %s", self.path, error)
