"""Who is on each channel and when they last spoke there."""
import threading
import time
from collections import defaultdict


class ChannelActivity:
    """Thread-safe; channels and nicks are matched case-insensitively."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.members = defaultdict(dict)      # chan -> {nick lower: nick}
        self.last_spoke = defaultdict(dict)   # chan -> {nick lower: timestamp}
        self.lock = threading.Lock()

    # ---------- events ----------

    def joined(self, chan, nick):
        with self.lock:
            self.members[chan.lower()][nick.lower()] = nick

    def listed(self, chan, nicks):
        """The server's NAMES list for chan."""
        with self.lock:
            for nick in nicks:
                self.members[chan.lower()][nick.lower()] = nick

    def spoke(self, chan, nick):
        with self.lock:
            self.members[chan.lower()][nick.lower()] = nick
            self.last_spoke[chan.lower()][nick.lower()] = self.clock()

    def left(self, chan, nick):
        with self.lock:
            self._remove(chan.lower(), nick.lower())

    def quit(self, nick):
        with self.lock:
            for chan in list(self.members):
                self._remove(chan, nick.lower())

    def renamed(self, old_nick, new_nick):
        with self.lock:
            for chan, members in self.members.items():
                if members.pop(old_nick.lower(), None) is None:
                    continue
                members[new_nick.lower()] = new_nick
                spoke_at = self.last_spoke[chan].pop(old_nick.lower(), None)
                if spoke_at is not None:
                    self.last_spoke[chan][new_nick.lower()] = spoke_at

    def forget_members(self):
        """After a reconnect: the NAMES lists of the rejoined channels rebuild membership."""
        with self.lock:
            self.members.clear()

    # ---------- questions ----------

    def members_of(self, chan):
        with self.lock:
            return list(self.members.get(chan.lower(), {}).values())

    def is_quiet(self, chan, for_seconds):
        """True when nobody has spoken on chan in the last for_seconds."""
        now = self.clock()
        with self.lock:
            spoke = self.last_spoke.get(chan.lower(), {})
            return all(now - at > for_seconds for at in spoke.values())

    def recent_speakers(self, chan, within_seconds):
        """Members who spoke on chan in the last within_seconds, most recent first."""
        now = self.clock()
        with self.lock:
            members = self.members.get(chan.lower(), {})
            spoke = self.last_spoke.get(chan.lower(), {})
            recent = [(at, key) for key, at in spoke.items()
                      if key in members and now - at <= within_seconds]
            return [members[key] for _, key in sorted(recent, reverse=True)]

    def _remove(self, chan, nick_key):
        self.members.get(chan, {}).pop(nick_key, None)
        self.last_spoke.get(chan, {}).pop(nick_key, None)
