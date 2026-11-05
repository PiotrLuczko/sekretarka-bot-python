"""Which of today's matches the bot already reminded each channel of, so its
match buddy is not asked about the same game every few minutes: drawn per
reply, the reminder came twice within eight seconds on a lively evening."""
import datetime
import threading
import time

REMINDER_INTERVAL = 3 * 60 * 60     # seconds between two match reminders on a channel


class MatchReminders:
    """Thread-safe; channels are matched case-insensitively."""

    def __init__(self, interval=REMINDER_INTERVAL, clock=time.time):
        self.interval = interval
        self.clock = clock
        self.last_reminder_at = {}      # chan -> timestamp
        self.reminded = {}              # chan -> (date, set of matches reminded of that day)
        self.lock = threading.Lock()

    def due_matches(self, chan, matches):
        """Those of matches not yet reminded of on chan today; none while the
        last reminder there is less than the interval old."""
        chan = chan.lower()
        with self.lock:
            last = self.last_reminder_at.get(chan)
            if last is not None and self.clock() - last < self.interval:
                return []
            done = self._reminded_today(chan)
        return [match for match in matches if match not in done]

    def reminded_of(self, chan, match):
        """The bot has just asked chan about match."""
        chan = chan.lower()
        with self.lock:
            self.last_reminder_at[chan] = self.clock()
            self.reminded[chan] = (self._today(), self._reminded_today(chan) | {match})

    def _reminded_today(self, chan):
        day, matches = self.reminded.get(chan, (None, frozenset()))
        return matches if day == self._today() else frozenset()

    def _today(self):
        return datetime.date.fromtimestamp(self.clock())
