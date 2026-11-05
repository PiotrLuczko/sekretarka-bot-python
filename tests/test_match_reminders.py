import datetime
import unittest

from sekretarkabot.match_reminders import MatchReminders

CHANNEL = "#religie"
SKRA = "Tauron Liga: Skra Bełchatów - Warta Zawiercie"
RESOVIA = "PlusLiga: Asseco Resovia - Jastrzębski Węgiel"
INTERVAL = 3 * 60 * 60
NOON = datetime.datetime(2026, 11, 4, 12, 0).timestamp()


class Clock:
    def __init__(self, now=NOON):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def reminders_after_skra(clock):
    """A channel just reminded of SKRA at the clock's time."""
    reminders = MatchReminders(interval=INTERVAL, clock=clock)
    reminders.reminded_of(CHANNEL, SKRA)
    return reminders


class MatchRemindersTest(unittest.TestCase):
    def test_every_match_is_due_before_any_reminder(self):
        reminders = MatchReminders(interval=INTERVAL, clock=Clock())

        self.assertEqual(reminders.due_matches(CHANNEL, [SKRA, RESOVIA]), [SKRA, RESOVIA])

    def test_nothing_is_due_right_after_a_reminder(self):
        reminders = reminders_after_skra(Clock())

        self.assertEqual(reminders.due_matches(CHANNEL, [SKRA, RESOVIA]), [])

    def test_after_the_interval_only_other_matches_are_due(self):
        clock = Clock()
        reminders = reminders_after_skra(clock)

        clock.advance(INTERVAL)

        self.assertEqual(reminders.due_matches(CHANNEL, [SKRA, RESOVIA]), [RESOVIA])

    def test_the_next_day_the_same_pairing_is_due_again(self):
        clock = Clock()
        reminders = reminders_after_skra(clock)

        clock.advance(24 * 60 * 60)

        self.assertEqual(reminders.due_matches(CHANNEL, [SKRA]), [SKRA])

    def test_other_channels_are_not_affected(self):
        reminders = reminders_after_skra(Clock())

        self.assertEqual(reminders.due_matches("#sport", [SKRA]), [SKRA])

    def test_channels_match_case_insensitively(self):
        reminders = reminders_after_skra(Clock())

        self.assertEqual(reminders.due_matches(CHANNEL.upper(), [SKRA]), [])


if __name__ == "__main__":
    unittest.main()
