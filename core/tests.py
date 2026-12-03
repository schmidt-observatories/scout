from django.test import SimpleTestCase

from .models import trend


class TrendTest(SimpleTestCase):
    def test_share_based(self):
        totals = [1000 * 1.05 ** i for i in range(12)]
        # a topic that keeps the same share of a growing field is not growing
        flat, _ = trend([t * 0.05 - 5 for t in totals], totals)
        self.assertAlmostEqual(flat, 0.0, places=6)
        # share doubling over 12 months is +100% a year
        double, fitted = trend([t * 0.05 * 2 ** (i / 12) - 5 for i, t in enumerate(totals)], totals)
        self.assertAlmostEqual(double, 1.0, places=6)
        self.assertAlmostEqual(fitted[0], 0.05 - 5 / totals[0], places=6)
        # months that were never downloaded are skipped, and too few months give no trend
        self.assertEqual(trend([3, 0, 4], [100, 0, 100])[0], 0.0)
        self.assertLess(trend([0] * 6 + [40] * 6, [1000] * 12)[0], 100)
