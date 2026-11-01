import os
import tempfile
import unittest

from sekretarkabot.memory import MAX_RESTORED_AGE, ConversationMemory
from sekretarkabot.minors import KnownMinors
from sekretarkabot.storage import JsonFile
from tests.fakes import FakeClock

CHANNEL = "#religie"
PRIVATE = "dm:ala"


def temporary_store(test, name):
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    return JsonFile(os.path.join(directory.name, name))


def is_channel(conv):
    return conv.startswith("#")


class ConversationMemoryTest(unittest.TestCase):
    def setUp(self):
        self.store = temporary_store(self, "conversations.json")
        self.clock = FakeClock()

    def memory(self, size=50):
        return ConversationMemory(size, is_channel, self.store, clock=self.clock)

    def test_keeps_the_latest_lines_oldest_first(self):
        memory = self.memory(size=2)
        for text in ["jeden", "dwa", "trzy"]:
            memory.add(CHANNEL, "ala", text)

        self.assertEqual(memory.history(CHANNEL), [("ala", "dwa"), ("ala", "trzy")])

    def test_restart_picks_up_a_recent_channel_conversation(self):
        self.memory().add(CHANNEL, "ala", "hej Sekretarka")
        self.clock.advance(60)

        self.assertEqual(self.memory().history(CHANNEL), [("ala", "hej Sekretarka")])

    def test_restart_forgets_private_conversations(self):
        memory = self.memory()
        memory.add(PRIVATE, "ala", "to tylko między nami")
        memory.add(CHANNEL, "ala", "hej")

        self.assertEqual(self.memory().history(PRIVATE), [])

    def test_restart_forgets_a_conversation_long_over(self):
        self.memory().add(CHANNEL, "ala", "hej")
        self.clock.advance(MAX_RESTORED_AGE + 1)

        self.assertEqual(self.memory().history(CHANNEL), [])

    def test_reply_goes_after_the_line_it_answered(self):
        memory = self.memory()
        memory.add(CHANNEL, "ala", "hej")
        memory.add(CHANNEL, "ala", "a jakie są mecze?")

        memory.add_reply(CHANNEL, "Sekretarka", "Hej, kochana!", answered=("ala", "hej"))

        self.assertEqual(memory.history(CHANNEL), [
            ("ala", "hej"), ("Sekretarka", "Hej, kochana!"), ("ala", "a jakie są mecze?")])

    def test_reply_to_a_line_no_longer_kept_goes_at_the_end_of_a_full_conversation(self):
        memory = self.memory(size=2)
        memory.add(CHANNEL, "ala", "jeden")
        memory.add(CHANNEL, "ala", "dwa")

        memory.add_reply(CHANNEL, "Sekretarka", "Trzy!", answered=("ala", "zero"))

        self.assertEqual(memory.history(CHANNEL), [("ala", "dwa"), ("Sekretarka", "Trzy!")])

    def test_last_speaker_of_a_new_conversation_is_nobody(self):
        self.assertEqual(self.memory().last_speaker(CHANNEL), "")

    def test_unreadable_file_starts_empty(self):
        with open(self.store.path, "w", encoding="utf-8") as f:
            f.write("[urwane")

        self.assertEqual(self.memory().history(CHANNEL), [])


class KnownMinorsTest(unittest.TestCase):
    def test_restart_keeps_the_protection(self):
        store = temporary_store(self, "minors.json")
        KnownMinors(store).add("Ola")

        self.assertTrue(KnownMinors(store).includes_any(["ala", "ola"]))

    def test_protection_follows_a_nick_change(self):
        minors = KnownMinors()
        minors.add("ola")

        minors.renamed("ola", "ola_nowa")

        self.assertTrue(minors.includes_any(["ola_nowa"]))

    def test_others_are_not_minors(self):
        minors = KnownMinors()
        minors.add("ola")

        self.assertFalse(minors.includes_any(["ala", "PEPSISEXIBOMBA"]))


if __name__ == "__main__":
    unittest.main()
