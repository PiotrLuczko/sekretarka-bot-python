import unittest

from sekretarkabot.follow_ups import FOLLOW_UP_WINDOW, OpenConversations, addressee_of
from tests.fakes import FakeClock

CHANNEL = "#test"


def conversations_with(nick, clock):
    conversations = OpenConversations(clock=clock)
    conversations.talked_with(CHANNEL, nick)
    return conversations


class OpenConversationsTest(unittest.TestCase):
    def test_partner_is_matched_case_insensitively(self):
        conversations = conversations_with("Ala", FakeClock())

        self.assertTrue(conversations.is_talking_with("#TEST", "ala"))

    def test_conversation_ends_after_the_window(self):
        clock = FakeClock()
        conversations = conversations_with("ala", clock)

        clock.advance(FOLLOW_UP_WINDOW + 1)

        self.assertFalse(conversations.is_talking_with(CHANNEL, "ala"))

    def test_talking_with_someone_else_ends_the_previous_conversation(self):
        conversations = conversations_with("ala", FakeClock())

        conversations.talked_with(CHANNEL, "ola")

        self.assertFalse(conversations.is_talking_with(CHANNEL, "ala"))

    def test_partner_keeps_the_conversation_after_a_nick_change(self):
        conversations = conversations_with("ala", FakeClock())

        conversations.renamed("ala", "ala_away")

        self.assertTrue(conversations.is_talking_with(CHANNEL, "ala_away"))

    def test_no_conversation_on_another_channel(self):
        conversations = conversations_with("ala", FakeClock())

        self.assertFalse(conversations.is_talking_with("#inny", "ala"))


class AddresseeTest(unittest.TestCase):
    def test_finds_the_nick_a_line_starts_with(self):
        for text, nick in [("ola: hej", "ola"), ("ola, co tam?", "ola"),
                           ("  [ola]: hej", "[ola]"), ("a u mnie pada", ""), ("hej: tak", "hej")]:
            with self.subTest(text=text):
                self.assertEqual(addressee_of(text), nick)


if __name__ == "__main__":
    unittest.main()
