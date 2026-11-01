import os
import tempfile
import unittest

from sekretarkabot.invites import InvitedChannels


class InvitedChannelsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "invited_channels.txt")

    def test_remembered_after_restart(self):
        InvitedChannels(self.path, limit=5).add("#Kawiarnia")

        restarted = InvitedChannels(self.path, limit=5)

        self.assertEqual(restarted.names(), ["#Kawiarnia"])
        self.assertTrue(restarted.contains("#kawiarnia"))

    def test_removed_channel_is_forgotten_after_restart(self):
        invited = InvitedChannels(self.path, limit=5)
        invited.add("#a")
        invited.add("#b")

        invited.remove("#A")

        self.assertEqual(InvitedChannels(self.path, limit=5).names(), ["#b"])

    def test_no_room_at_limit(self):
        invited = InvitedChannels(self.path, limit=1)

        invited.add("#a")

        self.assertFalse(invited.has_room())

    def test_lowered_limit_applies_to_saved_list(self):
        invited = InvitedChannels(self.path, limit=3)
        for chan in ("#a", "#b", "#c"):
            invited.add(chan)

        self.assertEqual(len(InvitedChannels(self.path, limit=2).names()), 2)

    def test_no_file_means_no_channels(self):
        self.assertEqual(InvitedChannels(self.path, limit=5).names(), [])


if __name__ == "__main__":
    unittest.main()
