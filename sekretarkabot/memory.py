"""The recent lines of each conversation, which become the model's context.

Channel conversations are kept in a file, so a restart (the service restarts
often: deploys, config changes) does not make the bot forget what was just
said. Private conversations stay in memory only: they are nobody else's
business and not worth a file on the Pi."""
import threading
import time
from collections import defaultdict, deque

MAX_RESTORED_AGE = 6 * 3600     # seconds; an older conversation is over, not to be picked up again


class ConversationMemory:
    def __init__(self, size, is_kept, store=None, clock=time.time):
        """size: lines kept per conversation; is_kept(conv): whether a
        conversation goes to the store (JsonFile, None = memory only)."""
        self.size = size
        self.is_kept = is_kept
        self.store = store
        self.clock = clock
        self.lock = threading.Lock()
        self.lines = defaultdict(self._new_conversation)
        self._restore()

    def add(self, conv, nick, text):
        with self.lock:
            self.lines[conv].append((nick, text))
            if self.is_kept(conv):
                self._save()

    def add_reply(self, conv, nick, text, answered):
        """Adds the bot's reply right after `answered`, the last line it saw,
        so lines written while it was being written come after it and still
        read as waiting for an answer. Without that line, at the end."""
        with self.lock:
            lines = self.lines[conv]
            position = _position_after(lines, answered)
            if len(lines) == lines.maxlen:
                lines.popleft()
                position = max(position - 1, 0)
            lines.insert(position, (nick, text))
            if self.is_kept(conv):
                self._save()

    def history(self, conv):
        """(nick, text) pairs, oldest first."""
        with self.lock:
            return list(self.lines.get(conv, ()))

    def last_speaker(self, conv):
        """The nick of the latest line, or "" in a conversation not started yet."""
        with self.lock:
            lines = self.lines.get(conv)
            return lines[-1][0] if lines else ""

    def forget(self, conv):
        with self.lock:
            if self.lines.pop(conv, None) is not None and self.is_kept(conv):
                self._save()

    def _new_conversation(self):
        return deque(maxlen=self.size)

    def _restore(self):
        if not self.store:
            return
        stored = self.store.load(empty={})
        if not isinstance(stored, dict) or self.clock() - stored.get("saved_at", 0) > MAX_RESTORED_AGE:
            return
        for conv, lines in stored.get("conversations", {}).items():
            self.lines[conv].extend((nick, text) for nick, text in lines)

    def _save(self):
        if not self.store:
            return
        kept = {conv: [list(line) for line in lines]
                for conv, lines in self.lines.items() if self.is_kept(conv)}
        self.store.save({"saved_at": self.clock(), "conversations": kept})


def _position_after(lines, line):
    """The index just after the last occurrence of line, or the end."""
    for index in range(len(lines) - 1, -1, -1):
        if lines[index] == line:
            return index + 1
    return len(lines)
