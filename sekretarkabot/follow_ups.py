"""Who the bot is talking with on each channel, so their next lines count as
said to it even when they do not repeat its name."""
import re
import threading
import time

FOLLOW_UP_WINDOW = 5 * 60       # seconds after the bot's last line to someone

# IRC clients address a person with "nick: text" or "nick, text"
_ADDRESSEE_RE = re.compile(r"^\s*([^\s:,]+)\s*[:,]")


class OpenConversations:
    """Thread-safe; channels and nicks are matched case-insensitively."""

    def __init__(self, window=FOLLOW_UP_WINDOW, clock=time.time):
        self.window = window
        self.clock = clock
        self.partners = {}              # chan -> (nick lower, timestamp of the bot's line)
        self.lock = threading.Lock()

    def talked_with(self, chan, nick):
        """The bot has just said something to nick on chan."""
        with self.lock:
            self.partners[chan.lower()] = (nick.lower(), self.clock())

    def renamed(self, old_nick, new_nick):
        with self.lock:
            for chan, (partner, since) in list(self.partners.items()):
                if partner == old_nick.lower():
                    self.partners[chan] = (new_nick.lower(), since)

    def is_talking_with(self, chan, nick):
        """True when the bot's last line on chan went to nick within the window."""
        with self.lock:
            partner, since = self.partners.get(chan.lower(), ("", 0.0))
        return partner == nick.lower() and self.clock() - since <= self.window


def addressee_of(text):
    """The nick a line starts by addressing ("ola: hej" -> "ola"), or ""."""
    found = _ADDRESSEE_RE.match(text)
    return found.group(1) if found else ""
