from django.test import SimpleTestCase

from .models import trend


class TrendTest(SimpleTestCase):
    def test_share_based(self):
        totals = [1000 * 1.05 ** i for i in range(12)]
        floor = 5 / (sum(totals) / 12)
        # a topic that keeps the same share of a growing field is not growing, however small it is
        for share in (0.05, 0.002):
            self.assertAlmostEqual(trend([t * share for t in totals], totals)[0], 0.0, places=6)
        # share (plus the small floor) doubling over 12 months is +100% a year
        double, fitted = trend([t * ((0.05 + floor) * 2 ** (i / 12) - floor) for i, t in enumerate(totals)], totals)
        self.assertAlmostEqual(double, 1.0, places=6)
        self.assertAlmostEqual(fitted[0], 0.05, places=6)
        # months that were never downloaded are skipped, and too few months give no trend
        self.assertEqual(trend([3, 0, 4], [100, 0, 100])[0], 0.0)
        self.assertLess(trend([0] * 6 + [40] * 6, [1000] * 12)[0], 100)
