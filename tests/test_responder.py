import unittest

from sekretarkabot.ai import (ADDRESSEE_NOTE, ALL_PROMPTS, ANSWER_HINT, JOIN_THREAD_HINT, CHASTE_NOTE, CHEEKY_HINT, ENGAGE_TOPIC_NOTE, JOKE_HINT, JOKE_REQUEST, MATCH_REMINDER, NEWS_HINT,
                              GENDER_NOTE, PROPS_REST_NOTE,
                              QUESTION_ENDING, RESULTS_HINT, RESULTS_UNKNOWN, ROLE_REMINDER,
                              SCHEDULE_HINT, SCHEDULE_UNKNOWN,
                              STATEMENT_ENDING, UNRAISED_TOPIC_CORRECTION,
                              SYSTEM_PROMPT, TONED_DOWN_SYSTEM_PROMPT,
                              TOPIC_QUESTION)
import datetime

from sekretarkabot.fixtures import LEAGUE_TIMEZONE, Fixture, Status
from sekretarkabot.genders import Gender, GenderBook
from sekretarkabot.responder import ChannelTopic, Prompting, ReplyChances, Responder
from sekretarkabot.safety import (IN_CHARACTER_FALLBACKS, ReplyGuard,
                                  SlidingWindowLimiter)
from tests.fakes import FixedFixtures, FixedNews, ScriptedBackend

BOT = "Sekretarka"
HISTORY = [("ala", "Sekretarka, jak tam?")]
# a line that asks the bot nothing, which leaves room for a channel topic question
REMARK = [("ala", "Sekretarka, wróciłam właśnie z rekolekcji")]
# a remark that uses a word of the channel's topic, so a topic question may follow it
MENTIONS_RELIGION = [("ala", "Sekretarka, wróciłam właśnie z rozmowy o religii")]
GOOD = "Wszystko w kalendarzu, kochanie - a u Ciebie?"
OUT_OF_ROLE = "Jako model językowy nie mam uczuć."


HEADLINE = "Polscy siatkarze na podium. W ostatnim meczu wygrali z Ukrainą"


def create_responder(call_limit=100, asks_question=False, headline="", results=(), matches=(),
                     fixtures=None, genders=None):
    return Responder(ReplyGuard(protected_texts=ALL_PROMPTS),
                     SlidingWindowLimiter(call_limit, 60),
                     FixedNews(headline, matches=matches, results=results),
                     fixtures or FixedFixtures(),
                     genders or GenderBook(),
                     should_ask_question=lambda: asks_question)


class ReplyTest(unittest.TestCase):
    def test_good_reply_is_used_as_is(self):
        backend = ScriptedBackend(GOOD)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, GOOD)
        self.assertEqual(len(backend.requests), 1)

    def test_every_request_closes_with_role_reminder(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertIn(ROLE_REMINDER, backend.last_user_turn)

    def test_drawn_question_asks_to_end_with_one(self):
        backend = ScriptedBackend(GOOD)

        create_responder(asks_question=True).reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertTrue(backend.last_user_turn.endswith(QUESTION_ENDING))

    def test_otherwise_asks_to_end_without_question(self):
        backend = ScriptedBackend(GOOD)

        create_responder(asks_question=False).reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertTrue(backend.last_user_turn.endswith(STATEMENT_ENDING))

    def test_out_of_role_reply_is_retried_with_correction(self):
        backend = ScriptedBackend(OUT_OF_ROLE, GOOD)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, GOOD)
        self.assertIn("Zostań w roli", backend.last_user_turn)

    def test_reply_failing_twice_is_rejected(self):
        backend = ScriptedBackend(OUT_OF_ROLE)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertTrue(draft.is_rejected)
        self.assertEqual(draft.text, "")

    def test_flirty_persona_by_default(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(backend.last_system_prompt, SYSTEM_PROMPT)

    def test_toned_down_persona_when_requested(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, HISTORY, BOT, is_toned_down=True)

        self.assertEqual(backend.last_system_prompt, TONED_DOWN_SYSTEM_PROMPT)

    def test_model_output_is_tidied(self):
        backend = ScriptedBackend(f"<think>hmm</think>{BOT}: **{GOOD}**")

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, GOOD)


ALWAYS_CHEEKY = ReplyChances(cheeky=100)
ALWAYS_JOKING = ReplyChances(joke=100)


def reply_turn(history=HISTORY, is_toned_down=False, results=(), matches=(), fixtures=None,
               headline="", **options):
    """The closing user turn the model gets for a reply."""
    backend = ScriptedBackend(GOOD)
    create_responder(results=results, matches=matches, fixtures=fixtures, headline=headline).reply(
        backend, history, BOT, is_toned_down=is_toned_down, **options)
    return backend.last_user_turn


class CheekyTest(unittest.TestCase):
    def test_bolder_remark_is_allowed_when_drawn(self):
        self.assertIn(CHEEKY_HINT, reply_turn(chances=ALWAYS_CHEEKY))

    def test_bolder_remark_is_not_allowed_when_not_drawn(self):
        self.assertNotIn(CHEEKY_HINT, reply_turn())

    def test_never_with_a_minor_in_the_conversation(self):
        self.assertNotIn(CHEEKY_HINT, reply_turn(is_toned_down=True, chances=ALWAYS_CHEEKY))

    def test_never_next_to_a_channel_topic_question(self):
        self.assertNotIn(CHEEKY_HINT, reply_turn(MENTIONS_RELIGION, chances=ALWAYS_CHEEKY, topic=ALWAYS_RELIGION))

    def test_never_in_openers(self):
        backend = ScriptedBackend(GOOD)

        create_responder().opener(backend, HISTORY, BOT, target="ola")

        self.assertNotIn(CHEEKY_HINT, backend.last_user_turn)


NEVER_CHEEKY = ReplyChances(cheeky=0)


class ChasteTest(unittest.TestCase):
    def test_channel_without_cheek_asks_for_a_chaste_reply(self):
        self.assertIn(CHASTE_NOTE, reply_turn(chances=NEVER_CHEEKY))

    def test_channel_with_cheek_drawn_gets_no_chaste_note(self):
        self.assertNotIn(CHASTE_NOTE, reply_turn(chances=ALWAYS_CHEEKY))

    def test_toned_down_persona_needs_no_chaste_note(self):
        self.assertNotIn(CHASTE_NOTE, reply_turn(is_toned_down=True, chances=NEVER_CHEEKY))


class JokeTest(unittest.TestCase):
    ASKS_FOR_JOKE = [("ala", "Sekretarko, opowiedz jakiś dowcip")]

    def test_asked_for_a_joke_tells_one(self):
        self.assertIn(JOKE_REQUEST, reply_turn(self.ASKS_FOR_JOKE))

    def test_unasked_joke_when_drawn(self):
        self.assertIn(JOKE_HINT, reply_turn(chances=ALWAYS_JOKING))

    def test_no_unasked_joke_when_not_drawn(self):
        self.assertNotIn(JOKE_HINT, reply_turn())

    def test_clean_jokes_stay_with_a_minor_in_the_conversation(self):
        self.assertIn(JOKE_HINT, reply_turn(is_toned_down=True, chances=ALWAYS_JOKING))


class UnansweredLinesTest(unittest.TestCase):
    def test_question_followed_by_a_remark_still_gets_its_answer(self):
        history = [("PEPSISEXIBOMBA", "A jakie są mecze?"),
                   ("PEPSISEXIBOMBA", "(Sekretarka miażdży system - jest lepsza niż rid)")]

        self.assertIn(SCHEDULE_UNKNOWN, reply_turn(history))

    def test_question_the_bot_already_answered_is_not_answered_again(self):
        history = [("ala", "A jakie są mecze?"), (BOT, "Nie wiem, kochanie."), ("ala", "szkoda")]

        self.assertNotIn(SCHEDULE_UNKNOWN, reply_turn(history))


class ReplyLengthTest(unittest.TestCase):
    def reply_text(self, answer, asks_question=False, history=HISTORY):
        backend = ScriptedBackend(answer)
        return create_responder(asks_question=asks_question).reply(
            backend, history, BOT, is_toned_down=False).text

    def test_long_reply_is_cut_to_two_sentences(self):
        answer = "Pierwsze zdanie. Drugie zdanie! Trzecie zdanie. Czwarte?"

        self.assertEqual(self.reply_text(answer, asks_question=True), "Pierwsze zdanie. Drugie zdanie!")

    def test_question_added_against_the_instruction_is_dropped(self):
        answer = "Pralka to Pralka, kochanie. A Ty komu kibicujesz?"

        self.assertEqual(self.reply_text(answer), "Pralka to Pralka, kochanie.")

    def test_a_reply_that_is_only_a_question_stays(self):
        self.assertEqual(self.reply_text("A Ty komu kibicujesz?"), "A Ty komu kibicujesz?")

    def test_asked_for_question_is_kept(self):
        answer = "Pralka to Pralka, kochanie. A Ty komu kibicujesz?"

        self.assertEqual(self.reply_text(answer, asks_question=True), answer)

    def test_no_question_twice_in_a_row(self):
        history = [(BOT, "A Ty komu kibicujesz?"), ("ala", "Wiśle")]
        backend = ScriptedBackend(GOOD)
        create_responder(asks_question=True).reply(backend, history, BOT, is_toned_down=False)

        self.assertTrue(backend.last_user_turn.endswith(STATEMENT_ENDING))

    def test_ellipsis_and_quoted_question_do_not_end_a_sentence(self):
        answer = ('Nie taka zła, jak ją malują... choć czeka na odpowiedź. '
                  'Poprawiam notatkę: "przystojniak?" - pod znakiem zapytania.')

        self.assertEqual(self.reply_text(answer, asks_question=True), answer)

    def test_emoji_stays_with_its_sentence(self):
        answer = "Zawsze jest pora na kawę. 😊 Ale dziś herbata! A u Ciebie?"

        self.assertEqual(self.reply_text(answer, asks_question=True), "Zawsze jest pora na kawę. 😊 Ale dziś herbata!")

    def test_opener_is_cut_to_two_sentences_too(self):
        backend = ScriptedBackend("Cześć! Widzę, że coś świętujecie. Co takiego?")

        draft = create_responder().opener(backend, HISTORY, BOT, target="thj")

        self.assertEqual(draft.text, "Cześć! Widzę, że coś świętujecie.")

    def test_dates_and_scores_are_not_sentence_ends(self):
        answer = "W poniedziałek 2.11 o 18:00 gra Zagłębie, a Lech wygrał 3:1. Kibicujesz?"

        self.assertEqual(self.reply_text(answer, asks_question=True), answer)


class OfficePropsTest(unittest.TestCase):
    COFFEE = "U mnie przy ekspresie zawsze jest pora na kawę, kochanie."
    OTHER = "Pralka to Pralka, a Wisła to Wisła - wierność godna medalu."

    def turn_after(self, *own_lines):
        history = [(BOT, line) for line in own_lines] + HISTORY
        return reply_turn(history)

    def test_props_get_a_rest_after_coming_up_in_a_recent_line(self):
        self.assertIn(PROPS_REST_NOTE, self.turn_after(self.COFFEE, self.OTHER, self.OTHER))

    def test_props_last_mentioned_before_the_recent_lines_are_fine(self):
        self.assertNotIn(PROPS_REST_NOTE,
                         self.turn_after(self.COFFEE, self.OTHER, self.OTHER, self.OTHER))

    def test_a_joke_is_not_coffee(self):
        joke = "Mam dla Ciebie kawał, kochanie."
        self.assertNotIn(PROPS_REST_NOTE, self.turn_after(joke, joke, joke))


class MatchResultTest(unittest.TestCase):
    QUESTION = [("ala", "Sekretarka, jaki był wynik meczu Skry?")]
    RESULTS = ["Jurajscy Rycerze rozbili rywali: Skra przegrała z Wartą 0:3.",
               "Lech lepszy od Wisły: Lech pokonał Wisłę 3:1."]

    def test_question_about_a_result_gets_the_latest_results(self):
        turn = reply_turn(self.QUESTION, results=self.RESULTS)

        self.assertIn(RESULTS_HINT.format(results="; ".join(self.RESULTS)), turn)

    def test_league_results_come_before_news_leads(self):
        played = fixture("Lech Poznań", "Wisła Kraków", day=1, status=Status.FINISHED, score="3:1")

        turn = reply_turn(self.QUESTION, results=self.RESULTS,
                          fixtures=FixedFixtures(results=[played]))

        results = "; ".join([played.describe_result(), *self.RESULTS])
        self.assertIn(RESULTS_HINT.format(results=results), turn)

    def test_without_results_the_model_is_told_it_knows_none(self):
        self.assertIn(RESULTS_UNKNOWN, reply_turn(self.QUESTION))

    def test_other_lines_get_no_results(self):
        self.assertNotIn("wynik", reply_turn(results=self.RESULTS))

    def test_no_results_when_butting_in(self):
        turn = reply_turn(self.QUESTION, results=self.RESULTS, prompting=Prompting.UNPROMPTED)

        self.assertNotIn(RESULTS_HINT.format(results="; ".join(self.RESULTS)), turn)


class TopicMentionTest(unittest.TestCase):
    TOPIC = ChannelTopic("religia, wiara, polityka")

    def test_recognizes_inflected_forms_of_the_topic(self):
        for line in ["co myślisz o religii", "straciłem wiarę", "znów o polityce", "RELIGIJNY spór"]:
            with self.subTest(line=line):
                self.assertTrue(self.TOPIC.is_mentioned_in(line))

    def test_ignores_lines_without_the_topic(self):
        for line in ["Sekretarka hej", "jadłeś skyrnik", "policja przyjechała"]:
            with self.subTest(line=line):
                self.assertFalse(self.TOPIC.is_mentioned_in(line))

    def test_words_too_short_to_identify_the_topic_are_skipped(self):
        self.assertFalse(ChannelTopic("religia i wiara").is_mentioned_in("ja i ty"))


class AddresseeTest(unittest.TestCase):
    TWO_PEOPLE = [("PEPSISEXIBOMBA", "jadłeś skyrnik"), ("Merovingian", "Sekretarka hej")]

    def test_a_reply_is_written_to_the_person_who_spoke_last(self):
        self.assertIn(ADDRESSEE_NOTE.format(nick="Merovingian"), reply_turn(self.TWO_PEOPLE))

    def test_butting_in_names_no_single_person(self):
        turn = reply_turn(self.TWO_PEOPLE, prompting=Prompting.UNPROMPTED)

        self.assertNotIn(ADDRESSEE_NOTE.format(nick="Merovingian"), turn)


class ButtingInTest(unittest.TestCase):
    QUESTION_TO_OTHERS = [("ala", "Ola, wierzysz w religię?")]

    def test_joins_the_running_thread(self):
        self.assertIn(JOIN_THREAD_HINT, reply_turn(prompting=Prompting.UNPROMPTED))

    def test_a_question_between_others_is_not_answered_as_its_own(self):
        turn = reply_turn(self.QUESTION_TO_OTHERS, prompting=Prompting.UNPROMPTED)

        self.assertNotIn(ANSWER_HINT.format(nick="ala"), turn)

    def test_does_not_steer_to_the_channel_topic(self):
        turn = reply_turn(MENTIONS_RELIGION, topic=ALWAYS_RELIGION, prompting=Prompting.UNPROMPTED)

        self.assertNotIn(TOPIC_QUESTION.format(topic="religia i wiara"), turn)

    def test_brings_up_no_headline(self):
        self.assertNotIn(HEADLINE, reply_turn(headline=HEADLINE, prompting=Prompting.UNPROMPTED))

    def test_a_request_for_a_joke_is_not_taken_up(self):
        turn = reply_turn(JokeTest.ASKS_FOR_JOKE, prompting=Prompting.UNPROMPTED)

        self.assertNotIn(JOKE_REQUEST, turn)

    def test_a_question_about_matches_is_not_taken_up(self):
        asks_for_matches = [("ala", "jakie dziś mecze?")]

        turn = reply_turn(asks_for_matches, matches=["Lech - Wisła"], prompting=Prompting.UNPROMPTED)

        self.assertNotIn("Lech - Wisła", turn)


def fixture(home, away, day, hour=18, status=Status.PLANNED, score=""):
    kickoff = datetime.datetime(2026, 11, day, hour, 0, tzinfo=LEAGUE_TIMEZONE)
    return Fixture("Ekstraklasa", home, away, kickoff, status, score)


class ScheduleTest(unittest.TestCase):
    QUESTION = [("ala", "Sekretarka, a jakie są dziś mecze?")]
    LEGIA = fixture("Legia Warszawa", "Lech Poznań", day=2)
    ANNOUNCED = "Tauron Liga kobiet: ŁKS Commercecon Łódź - LOTTO Chemik Police"

    def test_question_about_matches_gets_the_schedule_and_announcements(self):
        turn = reply_turn(self.QUESTION, matches=[self.ANNOUNCED],
                          fixtures=FixedFixtures(schedule=[self.LEGIA]))

        matches = f"{self.LEGIA.describe_planned()}; {self.ANNOUNCED}"
        self.assertIn(SCHEDULE_HINT.format(today="niedziela 1.11", matches=matches), turn)

    def test_announced_match_already_in_the_schedule_is_listed_once(self):
        announced = "Ekstraklasa: Legia Warszawa - Lech Poznań"

        turn = reply_turn(self.QUESTION, matches=[announced],
                          fixtures=FixedFixtures(schedule=[self.LEGIA]))

        self.assertNotIn(announced, turn)

    def test_without_matches_the_model_is_told_it_knows_none(self):
        self.assertIn(SCHEDULE_UNKNOWN, reply_turn(self.QUESTION))

    def test_other_lines_get_no_schedule(self):
        turn = reply_turn(matches=[self.ANNOUNCED], fixtures=FixedFixtures(schedule=[self.LEGIA]))

        self.assertNotIn(self.ANNOUNCED, turn)
        self.assertNotIn(self.LEGIA.pairing, turn)


class NewsTest(unittest.TestCase):
    def test_offered_headline_is_passed_to_the_model(self):
        backend = ScriptedBackend(GOOD)

        create_responder(headline=HEADLINE).reply(backend, REMARK, BOT, is_toned_down=False)

        self.assertIn(NEWS_HINT.format(headline=HEADLINE), backend.last_user_turn)

    def test_no_news_hint_without_a_headline(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertNotIn("aktualnej wiadomości", backend.last_user_turn)

    def test_openers_never_carry_news(self):
        backend = ScriptedBackend("Jak mija dzień?")

        create_responder(headline=HEADLINE).opener(backend, HISTORY, BOT, target="ola")

        self.assertNotIn(HEADLINE, backend.last_user_turn)


RELIGIOUS_OPENER = "Śledzisz te statystyki o religii w Polsce?"
ALWAYS_RELIGION = ChannelTopic("religia i wiara", chance=100)
NEVER_RELIGION = ChannelTopic("religia i wiara", chance=0)


class TopicTest(unittest.TestCase):
    def test_drawn_topic_asks_a_question_about_it(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, MENTIONS_RELIGION, BOT, is_toned_down=False, topic=ALWAYS_RELIGION)

        self.assertTrue(backend.last_user_turn.endswith(
            TOPIC_QUESTION.format(topic="religia i wiara")))

    def test_a_question_to_the_bot_is_answered_not_steered_to_the_topic(self):
        turn = reply_turn([("smaleck_beta", "Sekretarka, potrafisz dowcipkować?")], topic=ALWAYS_RELIGION)

        self.assertNotIn(TOPIC_QUESTION.format(topic="religia i wiara"), turn)

    def test_a_line_about_the_bots_looks_is_not_steered_to_the_topic(self):
        turn = reply_turn([("Merovingian", "Sekretarka opisz swoj avatar")], topic=ALWAYS_RELIGION)

        self.assertNotIn(TOPIC_QUESTION.format(topic="religia i wiara"), turn)

    def test_a_line_not_mentioning_the_topic_gets_no_topic_question(self):
        turn = reply_turn([("Merovingian", "Sekretarka hej")], topic=ALWAYS_RELIGION)

        self.assertNotIn(TOPIC_QUESTION.format(topic="religia i wiara"), turn)

    def test_topic_question_comes_without_a_headline(self):
        backend = ScriptedBackend(GOOD)

        create_responder(headline=HEADLINE).reply(backend, MENTIONS_RELIGION, BOT, is_toned_down=False,
                                                  topic=ALWAYS_RELIGION)

        self.assertNotIn(HEADLINE, backend.last_user_turn)

    def test_undrawn_topic_leaves_the_usual_ending(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, HISTORY, BOT, is_toned_down=False, topic=NEVER_RELIGION)

        self.assertTrue(backend.last_user_turn.endswith(STATEMENT_ENDING))

    def test_drawn_topic_lifts_the_opener_ban_on_it(self):
        backend = ScriptedBackend("Jak mija dzień?")

        create_responder().opener(backend, HISTORY, BOT, target="ola", topic=ALWAYS_RELIGION)

        self.assertIn(ENGAGE_TOPIC_NOTE.format(topic="religia i wiara"), backend.last_user_turn)

    def test_drawn_topic_lets_the_opener_ask_about_it(self):
        draft = create_responder().opener(ScriptedBackend(RELIGIOUS_OPENER), HISTORY, BOT,
                                          target="ola", topic=ALWAYS_RELIGION)

        self.assertEqual(draft.text, RELIGIOUS_OPENER)


MATCH = "Tauron Liga: Skra Bełchatów - Warta Zawiercie"


class MatchReminderTest(unittest.TestCase):
    def test_reply_asks_about_todays_match(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, REMARK, BOT, is_toned_down=False, match=MATCH)

        self.assertTrue(backend.last_user_turn.endswith(MATCH_REMINDER.format(match=MATCH)))

    def test_match_reminder_takes_precedence_over_topic(self):
        backend = ScriptedBackend(GOOD)

        create_responder().reply(backend, MENTIONS_RELIGION, BOT, is_toned_down=False,
                                 topic=ALWAYS_RELIGION, match=MATCH)

        self.assertNotIn("religia", backend.last_user_turn)

    def test_opener_asks_about_todays_match(self):
        backend = ScriptedBackend("Jak mija dzień?")

        create_responder().opener(backend, HISTORY, BOT, target="ola", match=MATCH)

        self.assertIn(MATCH_REMINDER.format(match=MATCH), backend.last_user_turn)


# kato_starszy asks after PEPSISEXIBOMBA spoke, as on #religie where the
# answer went to the wrong person
QUESTION_AFTER_A_REMARK = [("PEPSISEXIBOMBA", "sekretarka rządzi"),
                           ("kato_starszy", "Sekretarka: wolisz kawę?")]


class AnswerTest(unittest.TestCase):
    def test_question_is_answered_to_the_person_who_asked(self):
        turn = reply_turn(QUESTION_AFTER_A_REMARK)

        self.assertIn(ANSWER_HINT.format(nick="kato_starszy"), turn)

    def test_question_gets_no_headline(self):
        turn = reply_turn(QUESTION_AFTER_A_REMARK, headline=HEADLINE)

        self.assertNotIn(HEADLINE, turn)

    def test_question_gets_no_match_reminder(self):
        turn = reply_turn(QUESTION_AFTER_A_REMARK, match=MATCH)

        self.assertNotIn(MATCH, turn)

    def test_question_keeps_the_drawn_ending(self):
        turn = reply_turn(QUESTION_AFTER_A_REMARK)

        self.assertTrue(turn.endswith(STATEMENT_ENDING))

    def test_remark_is_not_treated_as_a_question(self):
        turn = reply_turn(REMARK)

        self.assertNotIn(ANSWER_HINT.format(nick="ala"), turn)


class EmptyResponseTest(unittest.TestCase):
    def test_empty_response_is_asked_again(self):
        backend = ScriptedBackend("", GOOD)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, GOOD)
        self.assertEqual(len(backend.requests), 2)

    def test_gives_up_after_one_more_empty_response(self):
        backend = ScriptedBackend("")

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, "")
        self.assertFalse(draft.is_rejected)
        self.assertEqual(len(backend.requests), 2)

    def test_no_repeat_without_budget(self):
        backend = ScriptedBackend("", GOOD)

        draft = create_responder(call_limit=1).reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, "")
        self.assertEqual(len(backend.requests), 1)


class BudgetTest(unittest.TestCase):
    def test_no_model_call_without_budget(self):
        backend = ScriptedBackend(GOOD)
        responder = create_responder(call_limit=1)
        responder.reply(backend, HISTORY, BOT, is_toned_down=False)

        draft = responder.reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, "")
        self.assertEqual(len(backend.requests), 1)
        self.assertFalse(responder.has_budget())


class FallbackTest(unittest.TestCase):
    def test_avoids_recently_used_line(self):
        history = [(BOT, line) for line in IN_CHARACTER_FALLBACKS[1:]]

        line = create_responder().fallback_line(history, BOT)

        self.assertEqual(line, IN_CHARACTER_FALLBACKS[0])


def book_with(**genders):
    book = GenderBook()
    for nick, gender in genders.items():
        book.remember(nick, gender)
    return book


class GenderTest(unittest.TestCase):
    def test_reply_names_the_gender_people_gave(self):
        backend = ScriptedBackend(GOOD)
        history = [("PEPSISEXIBOMBA", "nie jestem kobietą"), ("ala", "Sekretarka, jak tam?")]

        create_responder(genders=book_with(PEPSISEXIBOMBA=Gender.MALE, ala=Gender.FEMALE)).reply(
            backend, history, BOT, is_toned_down=False)

        people = "ala - kobieta; PEPSISEXIBOMBA - mężczyzna"
        self.assertIn(GENDER_NOTE.format(people=people), backend.last_user_turn)

    def test_reply_without_known_genders_has_no_note(self):
        self.assertNotIn("Płeć rozmówców", reply_turn())

    def test_opener_names_the_gender_of_its_target(self):
        backend = ScriptedBackend("Jak mija dzień?")

        create_responder(genders=book_with(ola=Gender.FEMALE)).opener(backend, HISTORY, BOT, target="ola")

        self.assertIn(GENDER_NOTE.format(people="ola - kobieta"), backend.last_user_turn)


POLITICAL_REPLY = "A tymczasem Mentzen wrzuca zdjęcie z politykami PSL-u."
POLITICAL_TALK = [("rupert__", "Trump grozi wycofaniem wojsk"), ("ala", "Sekretarka, i co ty na to")]
POLITICAL_HEADLINE = "Tusk zapowiada rekonstrukcję rządu"


class UnraisedTopicTest(unittest.TestCase):
    def test_reply_bringing_up_politics_nobody_raised_is_asked_for_again(self):
        backend = ScriptedBackend(POLITICAL_REPLY, GOOD)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertEqual(draft.text, GOOD)
        self.assertIn(UNRAISED_TOPIC_CORRECTION, backend.last_user_turn)

    def test_reply_sticking_to_unraised_politics_is_rejected(self):
        backend = ScriptedBackend(POLITICAL_REPLY)

        draft = create_responder().reply(backend, HISTORY, BOT, is_toned_down=False)

        self.assertTrue(draft.is_rejected)
        self.assertEqual(len(backend.requests), 2)

    def test_reply_may_follow_others_into_politics(self):
        backend = ScriptedBackend(POLITICAL_REPLY)

        draft = create_responder().reply(backend, POLITICAL_TALK, BOT, is_toned_down=False)

        self.assertEqual(draft.text, POLITICAL_REPLY)
        self.assertEqual(len(backend.requests), 1)

    def test_political_headline_is_not_offered_to_a_conversation_without_politics(self):
        self.assertNotIn(POLITICAL_HEADLINE, reply_turn(REMARK, headline=POLITICAL_HEADLINE))

    def test_political_headline_is_offered_to_a_conversation_about_politics(self):
        self.assertIn(POLITICAL_HEADLINE, reply_turn(POLITICAL_TALK, headline=POLITICAL_HEADLINE))

    def test_opener_may_follow_a_conversation_about_politics(self):
        opener = "Co sądzisz o tym, co Trump mówi o wojskach?"

        draft = create_responder().opener(ScriptedBackend(opener), POLITICAL_TALK, BOT, target="ola")

        self.assertEqual(draft.text, opener)

    def test_opener_never_brings_up_a_tragedy(self):
        talk = [("rupert__", "zginął w wypadku na A4")]

        draft = create_responder().opener(ScriptedBackend("Słyszałaś o tym wypadku na A4?"), talk, BOT,
                                          target="ola")

        self.assertTrue(draft.is_rejected)


class OpenerTest(unittest.TestCase):
    def test_opener_uses_neutral_prompt_for_target(self):
        backend = ScriptedBackend("Jak mija dzień?")

        draft = create_responder().opener(backend, HISTORY, BOT, target="ola")

        self.assertEqual(draft.text, "Jak mija dzień?")
        self.assertIn("ZAKAZ FLIRTU", backend.last_system_prompt)
        self.assertIn("ola", backend.last_system_prompt)

    def test_opener_bringing_up_a_touchy_topic_is_rejected(self):
        for opener in (RELIGIOUS_OPENER, "Co sądzisz o tym, co Trump mówi o wojskach?"):
            with self.subTest(opener=opener):
                draft = create_responder().opener(ScriptedBackend(opener), HISTORY, BOT, target="ola")

                self.assertTrue(draft.is_rejected)
                self.assertEqual(draft.text, "")


if __name__ == "__main__":
    unittest.main()
