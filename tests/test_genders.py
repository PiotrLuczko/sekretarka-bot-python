import os
import tempfile
import unittest

from sekretarkabot.genders import Gender, GenderBook, declared_gender
from sekretarkabot.storage import JsonFile


def temporary_store(test):
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    return JsonFile(os.path.join(directory.name, "genders.json"))


class DeclaredGenderTest(unittest.TestCase):
    def test_recognizes_men(self):
        for text in ["Sekretarka - ale ja nie jestem kobietą", "jestem facetem", "Jestem mężczyzną!",
                     "jestem prawdziwym chłopakiem", "nie jestem żadną dziewczyną"]:
            with self.subTest(text=text):
                self.assertIs(declared_gender(text), Gender.MALE)

    def test_recognizes_women(self):
        for text in ["jestem kobietą", "nie jestem facetem, Sekretarko", "jestem dorosłą dziewczyną",
                     "Jestem panią, nie panem"]:
            with self.subTest(text=text):
                self.assertIs(declared_gender(text), Gender.FEMALE)

    def test_says_nothing_about_others_or_company(self):
        for text in ["mój brat jest facetem", "jestem z facetem w kinie", "zalatwiłem sekretarkę",
                     "pogadam z kanałem", "jestem zmęczony"]:
            with self.subTest(text=text):
                self.assertIs(declared_gender(text), Gender.UNKNOWN)


class GenderBookTest(unittest.TestCase):
    def test_remembers_by_nick_regardless_of_case(self):
        book = GenderBook()

        book.remember("PEPSISEXIBOMBA", Gender.MALE)

        self.assertIs(book.of("pepsisexibomba"), Gender.MALE)
        self.assertIs(book.of("Pola"), Gender.UNKNOWN)

    def test_gender_follows_a_nick_change(self):
        book = GenderBook()
        book.remember("ola", Gender.FEMALE)

        book.renamed("ola", "ola_nowa")

        self.assertIs(book.of("ola_nowa"), Gender.FEMALE)

    def test_describes_only_known_people_once_in_order(self):
        book = GenderBook()
        book.remember("PEPSISEXIBOMBA", Gender.MALE)
        book.remember("Pola", Gender.FEMALE)

        self.assertEqual(book.describe(["PEPSISEXIBOMBA", "rid", "Pola", "PEPSISEXIBOMBA"]),
                         "PEPSISEXIBOMBA - mężczyzna; Pola - kobieta")

    def test_restart_remembers_from_the_file(self):
        store = temporary_store(self)
        GenderBook(store).remember("PEPSISEXIBOMBA", Gender.MALE)

        self.assertIs(GenderBook(store).of("PEPSISEXIBOMBA"), Gender.MALE)

    def test_unreadable_file_is_ignored(self):
        store = temporary_store(self)
        with open(store.path, "w", encoding="utf-8") as f:
            f.write("{nie json")

        self.assertIs(GenderBook(store).of("ola"), Gender.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
