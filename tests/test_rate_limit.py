import unittest

from sekretarkabot.safety import SlidingWindowLimiter
from tests.fakes import FakeClock


class SlidingWindowLimiterTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.limiter = SlidingWindowLimiter(limit=2, window=60, clock=self.clock)

    def test_blocks_after_limit_within_window(self):
        self.limiter.record("ala")
        self.limiter.record("ala")

        self.assertFalse(self.limiter.allows("ala"))

    def test_allows_again_after_window_passes(self):
        self.limiter.record("ala")
        self.limiter.record("ala")

        self.clock.advance(60)

        self.assertTrue(self.limiter.allows("ala"))

    def test_keys_are_independent(self):
        self.limiter.record("ala")
        self.limiter.record("ala")

        self.assertTrue(self.limiter.allows("ola"))


if __name__ == "__main__":
    unittest.main()
