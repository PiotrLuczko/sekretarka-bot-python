import unittest

from sekretarkabot.touchy_topics import TouchyTopic, touchy_topics_in


class TouchyTopicsTest(unittest.TestCase):
    def assertTouches(self, topic, *lines):
        for line in lines:
            with self.subTest(line=line):
                self.assertIn(topic, touchy_topics_in(line))

    def test_finds_tragedies(self):
        self.assertTouches(TouchyTopic.TRAGEDY, "oni się rzucili na dziewczynę, która była OFIARĄ",
                           "zginął w wypadku", "wojna na Ukrainie")

    def test_finds_politics_by_name_and_by_word(self):
        self.assertTouches(TouchyTopic.POLITICS, "Trump grozi wycofaniem wojsk",
                           "to takie kacapy...rezuny", "parę razy chwalił Fiutina",
                           "cała ustawa jest niekonstytucyjna", "polityka mnie nudzi")

    def test_finds_religion_in_any_form(self):
        self.assertTouches(TouchyTopic.RELIGION, "zamieszanie wokół religii",
                           "w kościele było pełno", "Sekretarka i Koran - dobry zestaw",
                           "czytam Pismo Święte")

    def test_everyday_talk_touches_nothing(self):
        for line in ("strzelił gola w ostatniej minucie", "rzadko tu bywam",
                     "wierzę, że wygrają", "księżyc dziś piękny", "idę do biblioteki",
                     "premiera filmu w piątek", "zamówiłem sobie pizzę", "Wisła przegrała"):
            with self.subTest(line=line):
                self.assertEqual(touchy_topics_in(line), frozenset())
