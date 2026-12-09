# FILE PURPOSE: tests the small rules behind what people read: the Health Score band that colours every score, the
# helpers that write counts and cycles into sentences, and the clock that orders every stored event.
# The base test class of the standard library (these tests need no app).
import unittest

# The band of a Health Score, and the four risk levels it returns.
from app.domain.enums import RiskLevel
# The function under test: the risk level a Health Score alone points to.
from app.domain.scoring import health_band
# The functions under test: whole numbers, counts and cycles in sentences.
from app.wording import about_cycles, plural, whole


# Tests of the Health Score band and the sentence helpers.
class WordingTests(unittest.TestCase):
    # The band changes exactly at the rule layer's Health Score limits: below 30, below 60, below 80.
    def test_the_health_band_follows_the_risk_rule_limits(self):
        # Each pair: (Health Score, expected band), on both sides of every limit.
        for health, band in [(0, RiskLevel.CRITICAL), (29.99, RiskLevel.CRITICAL), (30, RiskLevel.HIGH),
                             (59.99, RiskLevel.HIGH), (60, RiskLevel.MEDIUM), (79.99, RiskLevel.MEDIUM),
                             (80, RiskLevel.LOW), (100, RiskLevel.LOW)]:
            # The band must be the expected level.
            self.assertIs(health_band(health), band, health)

    # Whole numbers round a half up, as the browser does, so the page and the PDF show the same number.
    def test_whole_numbers_round_a_half_up_like_the_browser(self):
        # 82.5 is 83 (Python's round() would give 82), 30.5 is 31, 2.4 is 2, and -6.5 is -6 (towards the larger number).
        self.assertEqual([whole(82.5), whole(30.5), whole(2.4), whole(-6.5)], [83, 31, 2, -6])

    # Only a number written exactly "1" takes the singular.
    def test_plural_follows_the_number_as_written(self):
        # One engine, three engines, no engines, and an irregular plural.
        self.assertEqual([plural(1, "engine"), plural(3, "engine"), plural(0, "engine"), plural(2, "analysis", "analyses")],
                         ["1 engine", "3 engines", "0 engines", "2 analyses"])
        # Numbers given as text: "1" is singular, a decimal is plural.
        self.assertEqual([plural("1", "cycle"), plural("19.6", "cycle")], ["1 cycle", "19.6 cycles"])

    # Estimates of cycles are rounded, unsigned, singular for one, and never "about 0".
    def test_about_cycles_reads_naturally(self):
        # Many cycles, a negative effect (the sign is left to the verb), one cycle, and less than half a cycle.
        self.assertEqual([about_cycles(42.4), about_cycles(-6.3), about_cycles(1.4), about_cycles(0.3)],
                         ["about 42 cycles", "about 6 cycles", "about 1 cycle", "less than 1 cycle"])
        # Another noun, as used for the remaining life in the assessment summary.
        self.assertEqual(about_cycles(0, "flight cycle"), "less than 1 flight cycle")


# Tests of the clock that stamps every stored event.
class ClockTests(unittest.TestCase):
    # Many readings in a row never repeat or go back, even within one tick of the system clock.
    def test_every_moment_is_later_than_the_one_before(self):
        # The clock function under test, imported here so the class reads on its own.
        from app.clock import now_iso
        # Ten thousand timestamps taken as fast as possible (many fall within one clock tick).
        stamps = [now_iso() for _ in range(10_000)]
        # Every timestamp is strictly later than the previous one (ISO text of one zone sorts like time).
        self.assertTrue(all(a < b for a, b in zip(stamps, stamps[1:])))
