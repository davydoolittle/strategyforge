"""
Tests for P19.1 (sweep_events.py; RESEARCH_BACKLOG B18): sweep vs breakout,
both-sides bars dropped, equal-lows, the structure shift measured from i+4,
the CRT weekly event, de-clustering and the 590-test family.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import sweep_events as S  # noqa: E402

T0 = 1735689600


def flat(n=60):
    c = [100.0 + (0.3 if k % 2 else -0.3) for k in range(n)]
    o = [100.0] * n
    h = [x + 1.0 for x in c]
    l = [x - 1.0 for x in c]
    ts = [T0 + 3600 * k for k in range(n)]
    return ts, o, h, l, c


class TestScan(unittest.TestCase):
    def run_bar(self, low, close, high=None):
        ts, o, h, l, c = flat()
        i = 40
        l[i], c[i] = low, close
        if high is not None:
            h[i] = high
        ev, mu = S.scan(ts, o, h, l, c, 3600, 0, 2 ** 40, 20)
        return [e for e in ev if e["i"] == i], ev

    def test_sweep_and_breakout(self):
        e, _ = self.run_bar(97.0, 100.0)           # prior low 98.7, ATR about 2: depth > 0.1 ATR, closed back
        self.assertEqual((e[0]["kind"], e[0]["d"]), ("sweep", 1))
        e, _ = self.run_bar(97.0, 97.5)
        self.assertEqual(e[0]["kind"], "break")
        e, _ = self.run_bar(98.6, 100.0)            # too shallow
        self.assertEqual(e, [])
        e, _ = self.run_bar(97.0, 100.0, high=104.0)  # both sides: dropped
        self.assertEqual(e, [])

    def test_equal_lows_and_returns(self):
        e, _ = self.run_bar(97.0, 100.0)
        self.assertEqual(e[0]["equal"], 1)          # the alternating lows sit at the same level
        ts, o, h, l, c = flat()
        self.assertAlmostEqual(e[0]["ret_4"], c[44] / 100.0 - 1)
        self.assertAlmostEqual(e[0]["r4_4"], c[48] / c[44] - 1)

    def test_gap_in_the_window_drops_the_event(self):
        ts, o, h, l, c = flat()
        ts = ts[:30] + [t + 3600 for t in ts[30:]]
        l[40], c[40] = 97.0, 100.0
        ev, _ = S.scan(ts, o, h, l, c, 3600, 0, 2 ** 40, 20)
        self.assertEqual([e for e in ev if e["i"] == 40], [])


class TestTests(unittest.TestCase):
    def test_decluster_by_bars(self):
        ev = [{"i": i, "r": 1.0} for i in (10, 12, 14, 30)]
        self.assertEqual([e["i"] for e in S.decluster(ev, 4, "r")], [10, 14, 30])

    def test_crt_week(self):
        def day(y, m, d, o, h, l, c):
            return (int(datetime(y, m, d, tzinfo=timezone.utc).timestamp()), o, h, l, c)
        days = [day(2026, 6, 1, 100, 102, 99, 101), day(2026, 6, 2, 101, 101.5, 98, 100),   # Tue sweeps Mon low
                day(2026, 6, 3, 100, 103, 99.5, 102), day(2026, 6, 4, 102, 104, 101, 103),
                day(2026, 6, 8, 100, 102, 99, 101), day(2026, 6, 9, 101, 102, 100, 101),     # no sweep
                day(2026, 6, 11, 101, 102, 100, 100)]
        r = S.h6_test(days + days[:0], 2 ** 40)
        self.assertEqual((r["n1"], r["n2"]), (1, 2))
        self.assertAlmostEqual(r["mean1"], 103 / 100 - 1)

    def test_family_size_and_alpha(self):
        self.assertEqual(S.N_TESTS, 590)
        self.assertAlmostEqual(S.ALPHA, 0.05 / 590)
        rows = [("BTC-USD", "1h", 20, "H1", 4, {}, True), ("BTC-USD", "15m", 20, "H1", 4, {}, True)]
        self.assertEqual(S.gate(rows), [])           # one symbol at two timeframes is one
        self.assertEqual(S.gate(rows + [("SPY", "1d", 50, "H1", 8, {}, True)]), ["BTC-USD", "SPY"])


if __name__ == "__main__":
    unittest.main()
