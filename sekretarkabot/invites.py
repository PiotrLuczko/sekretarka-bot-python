"""Channels the bot was invited to, remembered across restarts."""
import logging
import os
import threading

log = logging.getLogger("sekretarkabot.invites")


class InvitedChannels:
    """A capped, file-backed set of channel names (one per line in the file)."""

    def __init__(self, path, limit):
        self.path = path
        self.limit = limit
        self.channels = {}  # lower-case name -> name as invited
        self.lock = threading.Lock()
        self._load()

    def names(self):
        with self.lock:
            return list(self.channels.values())

    def contains(self, chan):
        with self.lock:
            return chan.lower() in self.channels

    def has_room(self):
        with self.lock:
            return len(self.channels) < self.limit

    def add(self, chan):
        with self.lock:
            self.channels[chan.lower()] = chan
            self._save()

    def remove(self, chan):
        with self.lock:
            if self.channels.pop(chan.lower(), None) is not None:
                self._save()

    def _load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                name = line.strip()
                if name and len(self.channels) < self.limit:
                    self.channels[name.lower()] = name
        log.info("Remembered %d invited channel(s) from %s", len(self.channels), self.path)

    def _save(self):
        # written to a temporary file first, so a crash never leaves half a list
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as f:
            f.writelines(f"{name}\n" for name in self.channels.values())
        os.replace(temporary, self.path)
