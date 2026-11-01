"""Nicks of people who said they are under 18, remembered across restarts:
the flirty persona must stay off around them even after the bot restarts,
not only until then."""
import threading


class KnownMinors:
    def __init__(self, store=None):
        """store: JsonFile keeping the nicks (None = memory only)."""
        self.store = store
        self.lock = threading.Lock()
        stored = self.store.load(empty=[]) if self.store else []
        self.nicks = {nick for nick in stored if isinstance(nick, str)} if isinstance(stored, list) else set()

    def add(self, nick):
        with self.lock:
            if nick.lower() not in self.nicks:
                self.nicks.add(nick.lower())
                self._save()

    def renamed(self, old_nick, new_nick):
        """The protection follows the person, not the nick."""
        with self.lock:
            if old_nick.lower() in self.nicks and new_nick.lower() not in self.nicks:
                self.nicks.add(new_nick.lower())
                self._save()

    def includes_any(self, nicks):
        with self.lock:
            return any(nick.lower() in self.nicks for nick in nicks)

    def _save(self):
        if self.store:
            self.store.save(sorted(self.nicks))
