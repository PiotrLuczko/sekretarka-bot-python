import unittest

from sekretarkabot.intents import (asks_about_result, asks_about_schedule, asks_for_joke,
                                   is_bare_reaction, speaks_of_the_bot, speaks_of_the_bots_looks)


class BareReactionTest(unittest.TestCase):
    def test_recognizes_laughter_emoticons_and_acknowledgements(self):
        for text in ["hahaha", ":)", "xD", "ok", "aha", "hahah :D", "HEHE", "..."]:
            with self.subTest(text=text):
                self.assertTrue(is_bare_reaction(text))

    def test_an_answer_is_no_reaction(self):
        for text in ["tak", "nie", "kawę", "trąbka", "a u mnie pada deszcz", "haha, dobre to było"]:
            with self.subTest(text=text):
                self.assertFalse(is_bare_reaction(text))

    def test_a_question_is_no_reaction(self):
        self.assertFalse(is_bare_reaction("hahaha?"))


class SpeaksOfTheBotTest(unittest.TestCase):
    def test_recognizes_talk_about_the_bot(self):
        for text in ["ten bot to dramat jest", "z tym botem się nie da gadać"]:
            with self.subTest(text=text):
                self.assertTrue(speaks_of_the_bot(text))

    def test_ignores_other_lines(self):
        for text in ["robot kuchenny mi się zepsuł", "jesteś botem?", "a u mnie pada deszcz"]:
            with self.subTest(text=text):
                self.assertFalse(speaks_of_the_bot(text))


class BotsLooksTest(unittest.TestCase):
    def test_recognizes_lines_about_how_the_bot_looks(self):
        for text in ["Sekretarka opisz swoj avatar", "masz fajny awatar", "ale wyglądasz",
                     "opisz się", "opisz siebie"]:
            with self.subTest(text=text):
                self.assertTrue(speaks_of_the_bots_looks(text))

    def test_ignores_other_lines(self):
        for text in ["opisz mi tę sytuację", "jak to wygląda", "a u mnie pada deszcz"]:
            with self.subTest(text=text):
                self.assertFalse(speaks_of_the_bots_looks(text))


class ResultQuestionTest(unittest.TestCase):
    def test_recognizes_questions_about_a_result(self):
        for text in ["A jaki był wynik tego meczu Sekretarka?", "kto wygrał wczoraj?",
                     "Sekretarko, jak poszło Skrze?", "wygrała Legia?",
                     "znasz wyniki wczorajszych meczów?", "z jakim wynikiem skończyli?"]:
            with self.subTest(text=text):
                self.assertTrue(asks_about_result(text))

    def test_ignores_other_lines(self):
        for text in ["jak się masz?", "idę na mecz", "Legia wygrała, super"]:
            with self.subTest(text=text):
                self.assertFalse(asks_about_result(text))

    def test_the_verb_wynikac_is_no_question_about_a_result(self):
        for text in ["Z ustaleń serwisu wynika, że prokuratura zarzuca jej czyn",
                     "z tego wynikało coś innego", "co z tego wyniknie"]:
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
