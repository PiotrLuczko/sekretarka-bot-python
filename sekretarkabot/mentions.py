"""Recognizes when a message calls the bot: by its nick or by a nickname for it."""
import re

from .text import normalize_for_matching

PREFIX_WILDCARD = "*"
# What counts as part of a word around a name; IRC nicks may also contain these
_WORD_CHARS = r"0-9a-z_\[\]\\`^{}|-"


class MentionDetector:
    def __init__(self, nick, aliases=()):
        """aliases: extra names, e.g. Polish forms; "stem*" matches any word starting with stem."""
        names = [_exact_word(nick)] + [_alias_pattern(alias) for alias in aliases if alias]
        self.pattern = re.compile(
            rf"(?<![{_WORD_CHARS}])(?:{'|'.join(names)})(?![{_WORD_CHARS}])")

    def is_mentioned(self, text):
        return bool(self.pattern.search(normalize_for_matching(text)))


def _alias_pattern(alias):
    alias = alias.strip()
    if alias.endswith(PREFIX_WILDCARD):
        return re.escape(normalize_for_matching(alias[:-1])) + r"\w*"
    return _exact_word(alias)


def _exact_word(name):
    return re.escape(normalize_for_matching(name))
