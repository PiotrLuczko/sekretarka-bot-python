"""Text normalization for pattern matching (guards, nick mentions), so simple tricks don't slip past."""
import re
import unicodedata

# Users often skip Polish diacritics, so guard patterns are written in ASCII
# and matched against folded text.
_POLISH_FOLD = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
# Zero-width and other invisible characters used to split trigger words
_INVISIBLE_RE = re.compile(r"[­​-‏⁠-⁤﻿]")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_matching(text):
    """Lower-case ASCII-folded text with fullwidth/stylized letters and
    invisible characters removed, for pattern matching only (never shown)."""
    text = unicodedata.normalize("NFKC", text)
    text = _INVISIBLE_RE.sub("", text)
    text = text.translate(_POLISH_FOLD)
    return _WHITESPACE_RE.sub(" ", text).strip().lower()
