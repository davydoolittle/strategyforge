"""
Tests for P18.5 (poc_events.py; RESEARCH_BACKLOG B16): Wilder ADX, the
fixed-range profile (POC, 70 % value area), the consolidation-range rule, and a
synthetic consolidation, held breakout and POC retest, including re-arming and
the test rows. Run from the repo root:   python -m unittest discover -s tests -v
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import poc_events as P  # noqa: E402
import vwap_events as V  # noqa: E402

T0 = 1735689600            # 2025-01-01 00:00 UTC


def bars(closes, spread=1.0):
    ts = [T0 + 900 * k for k in range(len(closes))]
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) + spread for a, b in zip(o, closes)]
    l = [min(a, b) - spread for a, b in zip(o, closes)]
    return ts, o, h, l, list(closes), [1.0] * len(closes)


CHOP = [round(100.5 + 0.6 * math.sin(1.7 * k) + 0.3 * math.sin(0.9 * k), 3) for k in range(60)]
STORY = CHOP + [106, 108, 110, 112, 109, 105, 102, 100.5] + [101 + 0.8 * k for k in range(24)]


class TestIndicators(unittest.TestCase):
    def test_adx_high_in_trend_low_in_chop(self):
        ts, o, h, l, c, v = bars([100 + k for k in range(60)])
        self.assertGreater(P.adx(h, l, c)[-1], 50)
        ts, o, h, l, c, v = bars(CHOP)
        ax = P.adx(h, l, c)
        self.assertIsNone(ax[2 * P.ADX_N - 2])
        self.assertLess(ax[-1], 20)

    def test_profile_poc_and_value_area(self):
        h, l, v = [101, 101, 101, 110], [100, 100, 100, 109], [10, 10, 10, 1]
        poc, val, vah = P.profile(h, l, v, 0, 3)
        self.assertTrue(100 <= poc <= 101)
        self.assertTrue(val <= poc <= vah)
        self.assertLess(vah, 109)                         # 70 % sits inside the heavy block

    def test_range_needs_16_bars_low_adx_and_narrow_width(self):
        ts, o, h, l, c, v = bars(CHOP)
        L = P.range_lengths(ts, h, l, P.adx(h, l, c), V.atr(h, l, c))
        self.assertEqual(L[2 * P.ADX_N], 0)               # too short since ADX began
        self.assertGreaterEqual(L[-1], 16)
        s, e = P.range_at(L, len(ts) - 1)
        self.assertEqual(e, len(ts) - 1)
        ts2, o2, h2, l2, c2, v2 = bars([100 + 5 * k for k in range(60)])
        self.assertEqual(max(P.range_lengths(ts2, h2, l2, P.adx(h2, l2, c2), V.atr(h2, l2, c2))), 0)


class TestScan(unittest.TestCase):
    def test_breakout_then_first_poc_retest(self):
        s = bars(STORY)
        ev, sb = P.scan(*s, lo=T0, hi=T0 + 900 * len(STORY))
        self.assertGreaterEqual(len(ev), 1)
        e = ev[0]
        self.assertEqual((e["d"], e["ordinal"], e["i"]), (1, 1, 66))
        self.assertTrue(100 <= e["poc"] <= 101)
        self.assertGreaterEqual(e["range_bars"], 16)
        self.assertGreater(e["impulse_atr"], 1)
        self.assertAlmostEqual(e["ret_4"], STORY[70] / STORY[66] - 1)
        self.assertTrue(all(i > 61 and d == 1 for i, d in sb))

    def test_later_retest_needs_a_close_1_atr_beyond_the_poc(self):
        wobble = CHOP + [106, 108, 110, 112, 109, 105, 102, 100.5, 101.5, 100.6, 104, 106, 108, 104, 101, 100.4] \
            + [101 + 0.8 * k for k in range(24)]
        ev, _ = P.scan(*bars(wobble), lo=T0, hi=T0 + 900 * len(wobble))
        self.assertEqual([e["ordinal"] for e in ev][:2], [1, 2])
        self.assertGreater(ev[1]["i"], 70)                 # not the 101.5 / 100.6 wobble right after the first

    def test_close_beyond_the_opposite_edge_ends_the_setup(self):
        crash = CHOP + [106, 108, 110, 112, 105, 95, 90] + [90] * 30
        ev, sb = P.scan(*bars(crash), lo=T0, hi=T0 + 900 * len(crash))
        self.assertTrue(all(i <= 65 for i, d in sb if d == 1))          # the long setup ends at the 95 close
        self.assertTrue(all(i >= 66 for i, d in sb if d == -1))         # then the range breaks down: a short setup
        self.assertIn(-1, {d for _, d in sb})


class TestSessions(unittest.TestCase):
    def test_setup_ends_at_the_session_close_and_ranges_stay_in_session(self):
        import poc_nasdaq as PN
        import vwap_nasdaq as N
        s = bars(STORY)
        ev0, sb0 = P.scan(*s, lo=T0, hi=T0 + 900 * len(STORY))
        cut = 64                                            # a new session starts at bar 64
        ev1, sb1 = P.scan(*s, lo=T0, hi=T0 + 900 * len(STORY), first=[0] * cut + [cut] * (len(STORY) - cut))
        self.assertTrue(ev0 and not ev1)                    # the retest at 66 is in the next session
        self.assertTrue(all(i < cut for i, _ in sb1))
        ev2, _ = P.scan(*s, lo=T0, hi=T0 + 900 * len(STORY), first=[0] * 61 + [61] * (len(STORY) - 61))
        self.assertEqual(ev2, [])                           # the range ended in the previous session
        self.assertAlmostEqual(PN.ALPHA, 0.05 / 372)
        with N.five_minute_bars():
            day = 1751808600                                # 2025-07-06 13:30 UTC = 09:30 New York
            self.assertEqual(PN.session_firsts([day, day + 300, day + 86400]), [0, 0, 2])

    def test_gate_needs_qqq_and_three_stocks(self):
        import poc_nasdaq as PN
        rows = [("QQQ", "H8", 8, {"stat": 4.0}, True)] + \
               [(x, "H8", 8, {"stat": 1.0}, False) for x in ("AAPL", "MSFT", "NVDA")] + \
               [(x, "H8", 8, {"stat": -1.0}, False) for x in ("GOOGL", "AMZN")]
        self.assertEqual(PN.gate(rows), {8: True})
        rows[3] = ("NVDA", "H8", 8, {"stat": -0.2}, False)
        self.assertEqual(PN.gate(rows), {8: False})


class TestRows(unittest.TestCase):
    def test_eighteen_rows_and_signs(self):
        s = bars(STORY)
        ev, sb = P.scan(*s, lo=T0, hi=T0 + 900 * len(STORY))
        rows = []
        for pair in P.PAIRS:
            rows += P.tests_for(pair, ev, V.benchmark(s[0], s[4], sb), [])
        self.assertEqual(len(rows), 18)
        self.assertEqual({r[1] for r in rows}, {"H8", "H9", "H10"})
        self.assertAlmostEqual(P.ALPHA, 0.05 / 318)
        self.assertEqual(P.two_sided({"p": 0.99})["p"], 0.020000000000000018)


if __name__ == "__main__":
    unittest.main()
