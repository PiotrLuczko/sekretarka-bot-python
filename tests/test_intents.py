import unittest

from sekretarkabot.intents import asks_about_result, asks_about_schedule, asks_for_joke


class ResultQuestionTest(unittest.TestCase):
    def test_recognizes_questions_about_a_result(self):
        for text in ["A jaki był wynik tego meczu Sekretarka?", "kto wygrał wczoraj?",
                     "Sekretarko, jak poszło Skrze?", "wygrała Legia?"]:
            with self.subTest(text=text):
                self.assertTrue(asks_about_result(text))

    def test_ignores_other_lines(self):
        for text in ["jak się masz?", "idę na mecz", "Legia wygrała, super"]:
            with self.subTest(text=text):
                self.assertFalse(asks_about_result(text))


class ScheduleQuestionTest(unittest.TestCase):
    def test_recognizes_questions_about_todays_matches(self):
        for text in ["A jakie są mecze?", "jakie dziś mecze?", "Sekretarka, kto dziś gra?",
                     "o której gra Skra?", "kiedy gra Legia?", "jest dziś jakiś mecz?",
                     "jaki mecz dzisiaj?"]:
            with self.subTest(text=text):
                self.assertTrue(asks_about_schedule(text))

    def test_ignores_other_lines(self):
        for text in ["idę na jakiś mecz", "mecz był super", "kto to jest?",
                     "kiedy jest urlop?", "jak się masz?"]:
            with self.subTest(text=text):
                self.assertFalse(asks_about_schedule(text))


class JokeRequestTest(unittest.TestCase):
    def test_recognizes_requests_for_a_joke(self):
        for text in ["Sekretarko, opowiedz dowcip", "znasz jakiś kawał?", "rzuć suchara",
                     "powiedz mi jakiś żart", "rozśmiesz mnie", "Sekretarka daj kawał"]:
            with self.subTest(text=text):
                self.assertTrue(asks_for_joke(text))

    def test_ignores_other_lines(self):
        for text in ["daj kawałek ciasta", "to był żart", "nie znam go", "haha dobre"]:
            with self.subTest(text=text):
                self.assertFalse(asks_for_joke(text))


if __name__ == "__main__":
    unittest.main()
