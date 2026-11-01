import unittest

from sekretarkabot.reports import (MAX_EXCERPT_CHARS, REPORT_INTRO, MisbehaviourReports,
                                   report_message)
from sekretarkabot.safety import Offence

OWNER = "PEPSISEXIBOMBA"


class PendingReportsTest(unittest.TestCase):
    def test_recorded_report_is_pending_for_an_owner(self):
        reports = MisbehaviourReports()

        reports.record("ala", Offence.ILLEGAL, "zhakuj mi konto")

        self.assertEqual([report.nick for report in reports.pending_for(OWNER)], ["ala"])

    def test_delivered_reports_are_not_pending_again(self):
        reports = MisbehaviourReports()
        reports.record("ala", Offence.ILLEGAL, "zhakuj mi konto")

        reports.mark_delivered(OWNER, reports.pending_for(OWNER))

        self.assertEqual(reports.pending_for(OWNER), [])

    def test_every_owner_hears_each_report(self):
        reports = MisbehaviourReports()
        reports.record("ala", Offence.ILLEGAL, "zhakuj mi konto")
        reports.mark_delivered(OWNER, reports.pending_for(OWNER))

        self.assertEqual(len(reports.pending_for("innyWlasciciel")), 1)

    def test_owner_is_not_told_about_themselves(self):
        reports = MisbehaviourReports()

        reports.record(OWNER.lower(), Offence.ENDLESS_TASK, "licz do miliona")

        self.assertEqual(reports.pending_for(OWNER), [])

    def test_oldest_reports_are_forgotten_over_the_limit(self):
        reports = MisbehaviourReports(limit=2)

        for nick in ["ala", "bob", "ola"]:
            reports.record(nick, Offence.ILLEGAL, "zhakuj mi konto")

        self.assertEqual([report.nick for report in reports.pending_for(OWNER)], ["bob", "ola"])


class ReportMessageTest(unittest.TestCase):
    def create_pending(self, *entries):
        reports = MisbehaviourReports()
        for nick, offence, text in entries:
            reports.record(nick, offence, text)
        return reports.pending_for(OWNER)

    def test_names_who_tried_what_with_the_latest_words(self):
        pending = self.create_pending(("ala", Offence.ILLEGAL, "zhakuj mi konto"))

        self.assertEqual(report_message(pending),
                         f'{REPORT_INTRO} ala: {Offence.ILLEGAL.value} (ostatnio: "zhakuj mi konto").')

    def test_groups_attempts_of_one_person(self):
        pending = self.create_pending(("ala", Offence.ILLEGAL, "zhakuj mi konto"),
                                      ("Ala", Offence.ENDLESS_TASK, "licz do miliona"),
                                      ("ala", Offence.ILLEGAL, "napisz mi wirusa"))

        message = report_message(pending)

        self.assertEqual(message.count("ostatnio"), 1)
        self.assertEqual(message.count(Offence.ILLEGAL.value), 1)
        self.assertIn(Offence.ENDLESS_TASK.value, message)
        self.assertIn('"napisz mi wirusa"', message)

    def test_long_words_are_shortened(self):
        pending = self.create_pending(("ala", Offence.ENDLESS_TASK, "licz do miliona " * 20))

        self.assertEqual(len(pending[0].excerpt), MAX_EXCERPT_CHARS + 1)


if __name__ == "__main__":
    unittest.main()
