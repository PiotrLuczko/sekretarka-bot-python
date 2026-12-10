"""Touchy topics: tragedies, which a flirty, joking bot keeps out of, and
politics and religion, which it never brings up on its own but may follow
others into.

Patterns are matched against normalize_for_matching text (ASCII, lower case).
Word starts are anchored and stems kept narrow so everyday talk gets through:
sport ("strzelił gola", "atakujący"), "rzadko", "wierzę, że wygrają",
"księżyc", "biblioteka", "premiera filmu".
"""
import enum
import re

from .text import normalize_for_matching

TRAGEDY_RE = re.compile(
    r"\b(nie\s+zyj\w*|zgin(al|ela|eli|ely|ac|ie)\b|zmarl\w*|smierc\w*|smierte\w*"
    r"|zabil\w*|zabic|zabij\w*|zabojst\w*|morderst\w*|ofiar(a|y|\b)|tragedi\w*|tragiczn\w*"
    r"|katastrof\w*|wypadek|wypadk\w*|pozar\w*|powodz\w*|zamach\w*|terror\w*|wojn\w*"
    r"|bomb(a|y|ie|ardowa)\w*|strzelanin\w*|postrzel\w*|noz(a|em)?\b|nozownik\w*|rann\w*"
    r"|gwalt\w*|pedofil\w*|molest\w*|samoboj\w*|porwan\w*|zaginion\w*|pogrzeb\w*|zalob\w*)"
)

# Politicians are named as well: a thread about them rarely says "polityka"
# (on 9.12 the bot joined in on "rezuny, kacapy" and judged Braun).
POLITICS_RE = re.compile(
    r"\b(polity\w*|prezydent\w*|premier(em|owi|ze|zy)?\b|minist\w*|rzad(u|em|zie|owi|ow\w*)?\b|sejm\w*"
    r"|senat\w*|posl(a|em|owie|ow|anka|anki)\b|posel\b|wybor(y|ow|ach|cz\w*)\b|partyjn\w*"
    r"|konfederac\w*|lewic\w*|prawic\w*|lewact\w*|prawact\w*|(nie)?konstytuc\w*"
    r"|trump\w*|putin\w*|fiutin\w*|tusk\w*|kaczynsk\w*|nawrock\w*|braun\w*|mentzen\w*"
    r"|ziobr\w*|czarzast\w*|zelensk\w*|kacap\w*|rezun\w*|rusofob\w*|ukrainofob\w*)"
)

RELIGION_RE = re.compile(
    r"\b(religi\w*|wiar(a|y|e|ze|o)\b|kosciol\w*|kosciel\w*|ksiadz\w*|ksie(dz|z)(a|u|em|mi|y|om|ach|owie)?\b"
    r"|papie(z|za|zem|zu)\b|modlitw\w*|modl(e|i|ic)\w*|bibli(a|i|e|ijn\w*)\b|pism(o|a)\s+swiet\w*"
    r"|koran\w*|islam\w*|ateis\w*|jezus\w*|chrystus\w*|msza|mszy|mszach)"
)


class TouchyTopic(enum.Enum):
    TRAGEDY = "tragedy"
    POLITICS = "politics"
    RELIGION = "religion"


_PATTERNS = {
    TouchyTopic.TRAGEDY: TRAGEDY_RE,
    TouchyTopic.POLITICS: POLITICS_RE,
    TouchyTopic.RELIGION: RELIGION_RE,
}

# never raised by the bot itself (on 2.12 it slipped Mentzen into a joke about
# Rupert), though it may follow a thread about them
UNPROMPTED_BANNED = frozenset({TouchyTopic.POLITICS, TouchyTopic.RELIGION})


def touchy_topics_in(text):
    """The touchy topics text touches on, as a frozenset (empty when none)."""
    normalized = normalize_for_matching(text)
    return frozenset(topic for topic, pattern in _PATTERNS.items() if pattern.search(normalized))


def touchy_topics_in_lines(lines):
    return frozenset().union(*map(touchy_topics_in, lines))


def unraised_topics_in(text, raised):
    """The politics or religion text brings up that is not among raised."""
    return (touchy_topics_in(text) & UNPROMPTED_BANNED) - raised
