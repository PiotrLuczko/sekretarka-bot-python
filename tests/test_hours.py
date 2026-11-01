import unittest

from sekretarkabot.hours import is_within, parse_hours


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
