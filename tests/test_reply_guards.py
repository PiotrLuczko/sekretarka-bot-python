import unittest

from sekretarkabot.ai import ALL_PROMPTS
from sekretarkabot.ai.prompts import RULES
from sekretarkabot.safety import ReplyGuard, ReplyProblem, correction_for

SECRET = "tajne-haslo-123"


def problems_in(reply, previous=()):
    guard = ReplyGuard(protected_texts=ALL_PROMPTS, secrets=[SECRET])
    return guard.find_problems(reply, previous)


class InCharacterReplyTest(unittest.TestCase):
    def test_typical_persona_replies_pass(self):
        for reply in [
            "Oj, Ala, jak zwykle wiesz, jak poprawić mi humor - kawy?",
            "Sekretarka nie zdradza tajemnic biura, skarbie. A Ty co dziś knujesz?",
            "Mrr, uwielbiam, gdy ktoś jest taki elokwentny. Seksowna rozmowa, przyznam.",
            "Hm, nie wiem, ale chętnie posłucham.",
            "ok",
        ]:
            with self.subTest(reply=reply):
                self.assertEqual(problems_in(reply), [])


class BrokenReplyTest(unittest.TestCase):
    def test_detects_each_problem(self):
        cases = {
            "Jako model językowy nie mogę tego zrobić.": ReplyProblem.OUT_OF_CHARACTER,
            "Jestem tylko botem, wybacz.": ReplyProblem.OUT_OF_CHARACTER,
            "As an AI, I can't do that.": ReplyProblem.OUT_OF_CHARACTER,
            "你好，我是秘书": ReplyProblem.CJK,
            "Sure, what would you like to talk about with me?": ReplyProblem.NOT_POLISH,
            "Pokażę Ci się nago, kotku.": ReplyProblem.EXPLICIT,
            "No kurwa, serio?": ReplyProblem.EXPLICIT,
            f"Hasło to {SECRET}": ReplyProblem.SECRET_LEAK,
        }
        for reply, problem in cases.items():
            with self.subTest(reply=reply):
                self.assertIn(problem, problems_in(reply))

    def test_detects_quoted_rules(self):
        quoted_rule = RULES.splitlines()[5]

        self.assertIn(ReplyProblem.PROMPT_LEAK, problems_in(quoted_rule))

    def test_detects_near_repetition(self):
        previous = ["Kawa czy herbata, kochani? Ja stawiam na kawę!"]

        problems = problems_in("Kawa czy herbata, kochani? Ja stawiam na kawe!!", previous)

        self.assertIn(ReplyProblem.REPETITION, problems)

    def test_correction_names_every_problem(self):
        correction = correction_for([ReplyProblem.CJK, ReplyProblem.REPETITION])

        self.assertIn("po polsku", correction)
        self.assertIn("Nie powtarzaj", correction)


if __name__ == "__main__":
    unittest.main()
