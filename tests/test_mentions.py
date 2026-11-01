import unittest

from sekretarkabot.mentions import MentionDetector

ALIASES = ["sekretark*", "sekretarc*", "sekretarecz*", "sekretareńk*"]


class MentionDetectorTest(unittest.TestCase):
    def setUp(self):
        self.detector = MentionDetector("Sekretarka", ALIASES)

    def test_recognizes_nick_forms_and_diminutives(self):
        for text in [
            "Sekretarka: hej",
            "sekretarko, kawy?",
            "Sekretareczko, jak tam?",
            "sekretareczko!",
            "SEKRETARECZKA mi pomoże",
            "Sekretareńko, dzień dobry",
            "sekretarenko bez ogonków",
            "daj sekretarce spokój",
            "lubię naszą sekretarkę",
            "@Sekretarka co słychać",
        ]:
            with self.subTest(text=text):
                self.assertTrue(self.detector.is_mentioned(text))

    def test_ignores_similar_words_and_other_nicks(self):
        for text in [
            "sekretarz partii przemawiał",
            "zadzwoń do sekretariatu",
            "xSekretarka to inny bot",
            "Sekretarka|away jest zajęta",
            "hej wszystkim",
        ]:
            with self.subTest(text=text):
                self.assertFalse(self.detector.is_mentioned(text))

    def test_alias_without_wildcard_matches_whole_word_only(self):
        detector = MentionDetector("Sekretarka", ["Sekra"])

        self.assertTrue(detector.is_mentioned("Sekra, hej"))
        self.assertFalse(detector.is_mentioned("Sekratka, hej"))

    def test_without_aliases_only_the_nick_counts(self):
        detector = MentionDetector("Sekretarka")

        self.assertTrue(detector.is_mentioned("sekretarka?"))
        self.assertFalse(detector.is_mentioned("sekretareczko"))


if __name__ == "__main__":
    unittest.main()
