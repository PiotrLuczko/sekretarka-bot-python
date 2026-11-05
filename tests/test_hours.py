import datetime
import unittest

from sekretarkabot.hours import hour_at, is_within, parse_hours


class ParseHoursTest(unittest.TestCase):
    def test_reads_start_and_end(self):
        self.assertEqual(parse_hours(" 22-6 "), (22, 6))

    def test_rejects_anything_else(self):
        for text in ["8", "8-24", "a-b", "8-23-1", ""]:
            with self.subTest(text=text):
                self.assertIsNone(parse_hours(text))


class IsWithinTest(unittest.TestCase):
    def test_daytime_range_excludes_its_end(self):
        self.assertTrue(is_within(8, (8, 23)))
        self.assertTrue(is_within(22, (8, 23)))
        self.assertFalse(is_within(23, (8, 23)))

    def test_overnight_range_wraps_past_midnight(self):
        for hour, expected in [(21, True), (23, True), (0, True), (5, True), (6, False), (12, False)]:
            with self.subTest(hour=hour):
                self.assertEqual(is_within(hour, (21, 6)), expected)


if __name__ == "__main__":
    unittest.main()


class HourAtTest(unittest.TestCase):
    def test_counts_on_the_polish_clock_whatever_the_host_zone(self):
        evening_in_london = datetime.datetime(2026, 11, 4, 20, 30, tzinfo=datetime.timezone.utc)

        self.assertEqual(hour_at(evening_in_london.timestamp()), 21)

    def test_follows_summer_time(self):
        summer_evening = datetime.datetime(2026, 7, 4, 19, 30, tzinfo=datetime.timezone.utc)

        self.assertEqual(hour_at(summer_evening.timestamp()), 21)
