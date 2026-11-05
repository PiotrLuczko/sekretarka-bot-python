import unittest

from sekretarkabot.activity import ChannelActivity
from tests.fakes import FakeClock

CHANNEL = "#test"
HOUR = 3600


class ChannelActivityTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.activity = ChannelActivity(clock=self.clock)

    def test_recent_speakers_most_recent_first(self):
        self.activity.spoke(CHANNEL, "Ala")
        self.clock.advance(10)
        self.activity.spoke(CHANNEL, "Ola")

        self.assertEqual(self.activity.recent_speakers(CHANNEL, HOUR), ["Ola", "Ala"])

    def test_channel_is_quiet_once_nobody_spoke_for_a_while(self):
        self.activity.spoke(CHANNEL, "Ala")

        self.clock.advance(HOUR + 1)

        self.assertTrue(self.activity.is_quiet(CHANNEL, HOUR))

    def test_channel_is_not_quiet_right_after_someone_spoke(self):
        self.activity.spoke(CHANNEL, "Ala")

        self.assertFalse(self.activity.is_quiet(CHANNEL, HOUR))

    def test_speakers_outside_window_are_not_recent(self):
        self.activity.spoke(CHANNEL, "Ala")

        self.clock.advance(HOUR + 1)

        self.assertEqual(self.activity.recent_speakers(CHANNEL, HOUR), [])

    def test_names_list_adds_silent_members(self):
        self.activity.listed(CHANNEL, ["Ala", "Ola"])

        self.assertCountEqual(self.activity.members_of(CHANNEL), ["Ala", "Ola"])
        self.assertEqual(self.activity.recent_speakers(CHANNEL, HOUR), [])

    def test_leaving_removes_member_and_speech(self):
        self.activity.spoke(CHANNEL, "Ala")

        self.activity.left(CHANNEL.upper(), "ALA")

        self.assertEqual(self.activity.members_of(CHANNEL), [])
        self.assertEqual(self.activity.recent_speakers(CHANNEL, HOUR), [])

    def test_quit_removes_from_every_channel(self):
        self.activity.spoke(CHANNEL, "Ala")
        self.activity.joined("#inny", "Ala")

        self.activity.quit("Ala")

        self.assertEqual(self.activity.members_of(CHANNEL), [])
        self.assertEqual(self.activity.members_of("#inny"), [])

    def test_rename_keeps_recent_speech(self):
        self.activity.spoke(CHANNEL, "Ala")

        self.activity.renamed("Ala", "Ala_away")

        self.assertEqual(self.activity.recent_speakers(CHANNEL, HOUR), ["Ala_away"])

    def test_forget_members_keeps_nothing_stale(self):
        self.activity.listed(CHANNEL, ["Ala"])

        self.activity.forget_members()

        self.assertEqual(self.activity.members_of(CHANNEL), [])


if __name__ == "__main__":
    unittest.main()
