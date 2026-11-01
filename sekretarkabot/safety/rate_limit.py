import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    """At most `limit` events per key within the last `window` seconds."""

    def __init__(self, limit, window, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self.events = defaultdict(deque)
        self.lock = threading.Lock()

    def allows(self, key=""):
        with self.lock:
            return len(self._recent(key)) < self.limit

    def record(self, key=""):
        with self.lock:
            self._recent(key).append(self.clock())

    def _recent(self, key):
        events = self.events[key]
        while events and self.clock() - events[0] >= self.window:
            events.popleft()
        return events
