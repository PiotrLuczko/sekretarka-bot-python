import unittest

from sekretarkabot.ai.conversation import (build_chat, drop_unfinished_sentence,
                                           strip_speaker_prefix, tidy_reply,
                                           with_user_note)

BOT = "Sekretarka"
SYSTEM = "system prompt"


def roles(messages):
    return [m["role"] for m in messages]


class BuildChatTest(unittest.TestCase):
    def test_bot_lines_become_assistant_and_roles_alternate(self):
        history = [("ala", "hej"), ("ola", "cześć"), (BOT, "witajcie"), ("ala", "co tam?")]

        messages = build_chat(SYSTEM, history, BOT)

        self.assertEqual(roles(messages), ["system", "user", "assistant", "user"])
        self.assertEqual(messages[1]["content"], "ala: hej\nola: cześć")
        self.assertEqual(messages[2]["content"], "witajcie")

    def test_leading_bot_lines_are_dropped(self):
        history = [(BOT, "stara odpowiedź"), ("ala", "hej")]

        messages = build_chat(SYSTEM, history, BOT)

        self.assertEqual(roles(messages), ["system", "user"])

    def test_closing_instruction_merges_into_last_user_turn(self):
        messages = build_chat(SYSTEM, [("ala", "hej")], BOT, closing_instruction="zaczep")

        self.assertEqual(roles(messages), ["system", "user"])
        self.assertTrue(messages[-1]["content"].endswith("\nzaczep"))

    def test_closing_instruction_follows_bot_line(self):
        history = [("ala", "hej"), (BOT, "hejka")]

        messages = build_chat(SYSTEM, history, BOT, closing_instruction="zaczep")

        self.assertEqual(roles(messages), ["system", "user", "assistant", "user"])

    def test_empty_history_still_ends_with_user_turn(self):
        messages = build_chat(SYSTEM, [], BOT, closing_instruction="zaczep")

        self.assertEqual(roles(messages), ["system", "user"])


class WithUserNoteTest(unittest.TestCase):
    def test_does_not_modify_the_original(self):
        messages = build_chat(SYSTEM, [("ala", "hej")], BOT)

        with_user_note(messages, "po polsku")

        self.assertEqual(messages[-1]["content"], "ala: hej")


class StripSpeakerPrefixTest(unittest.TestCase):
    def test_removes_own_nick_prefix(self):
        self.assertEqual(strip_speaker_prefix("sekretarka:  Hej!", BOT), "Hej!")

    def test_keeps_text_mentioning_nick_later(self):
        text = "Jestem Sekretarka: miło mi"
        self.assertEqual(strip_speaker_prefix(text, BOT), text)


class TidyReplyTest(unittest.TestCase):
    def test_removes_thinking_block(self):
        self.assertEqual(tidy_reply("<think>co by tu...</think>Hej!", BOT), "Hej!")

    def test_drops_unclosed_thinking_cut_by_token_limit(self):
        self.assertEqual(tidy_reply("<think>długie rozważania bez końca", BOT), "")

    def test_removes_markdown(self):
        self.assertEqual(tidy_reply("**Hej**, `kawa`?", BOT), "Hej, kawa?")

    def test_removes_quotes_around_whole_reply(self):
        self.assertEqual(tidy_reply("„Hej, skarbie!”", BOT), "Hej, skarbie!")

    def test_typographic_dashes_become_the_hyphen_people_type(self):
        self.assertEqual(tidy_reply("Kawa—owszem, a herbata – nigdy.", BOT),
                         "Kawa - owszem, a herbata - nigdy.")

    def test_keeps_hyphenated_words(self):
        self.assertEqual(tidy_reply("Bielsko-Biała, biało-czerwoni.", BOT),
                         "Bielsko-Biała, biało-czerwoni.")

    def test_keeps_roleplay_asterisks(self):
        self.assertEqual(tidy_reply("*poprawia okulary* No proszę.", BOT),
                         "*poprawia okulary* No proszę.")


class DropUnfinishedSentenceTest(unittest.TestCase):
    def test_keeps_reply_up_to_the_last_full_sentence(self):
        cut = "Cześć! U mnie pachnie kawą. A jak Twój dzień, coś się dzieje albo planuj"

        self.assertEqual(drop_unfinished_sentence(cut), "Cześć! U mnie pachnie kawą.")

    def test_keeps_closing_quote_and_ellipsis(self):
        self.assertEqual(drop_unfinished_sentence("Mówią „no proszę!” i tyle… A potem"),
                         "Mówią „no proszę!” i tyle…")

    def test_ignores_dots_inside_numbers(self):
        self.assertEqual(drop_unfinished_sentence("Mecz o 20.30? Chyba tak. Ale czy"),
                         "Mecz o 20.30? Chyba tak.")

    def test_nothing_left_without_a_full_sentence(self):
        self.assertEqual(drop_unfinished_sentence("Hej, a może byśmy tak dziś"), "")


if __name__ == "__main__":
    unittest.main()
