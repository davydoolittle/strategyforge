"""
Tests for P18.7 (poc_stack.py; RESEARCH_BACKLOG B19): completed non-overlapping
consolidations, the 12-deep level set known only after completion, arming at
1 ATR away, one event per bar for the nearest POC, the tags and the tests.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))

import poc_stack as S  # noqa: E402
from test_poc_events import CHOP, T0, bars  # noqa: E402


class TestConsolidations(unittest.TestCase):
    @staticmethod
    def lengths(n, windows):
        """L for windows [(start, end)]: bar start+15 .. end carries 16 .. end-start+1."""
        L = [0] * n
        for st, en in windows:
            for e in range(st + 15, en + 1):
                L[e] = e - st + 1
        return L

    def test_completed_ranges_do_not_overlap(self):
        n = 80
        ones = ([1.0] * n, [0.5] * n, [1.0] * n)
        L = self.lengths(n, [(0, 30), (20, 45)])            # the second window starts inside the first
        self.assertEqual([(s, e) for s, e, _, _ in S.consolidations(L, *ones)], [(0, 30)])
        L2 = self.lengths(n, [(0, 30), (40, 70)])
        cons = S.consolidations(L2, *ones)
        self.assertEqual([(s, e) for s, e, _, _ in cons], [(0, 30), (40, 70)])
        self.assertEqual(cons[0][3], 31.0)                  # range volume


class TestScan(unittest.TestCase):
    def story(self):
        up = [107 + 0.8 * k for k in range(30)]
        down = [up[-1] - 1.2 * k for k in range(1, 30)]
        closes = CHOP + [106, 108] + up + down + [down[-1] + 0.5 * k for k in range(30)]
        return closes

    def test_touch_after_moving_away(self):
        closes = self.story()
        s = bars(closes)
        ev, mu = S.scan(*s, lo=T0, hi=T0 + 900 * len(closes))
        self.assertTrue(ev)
        e = ev[0]
        self.assertEqual((e["recency_rank"], e["volume_rank"], e["ordinal"], e["stack_size"]), (1, 1, 1, 1))
        self.assertTrue(99.5 <= e["poc"] <= 101.5)
        self.assertEqual(e["d"], 1)                         # price came back down onto the POC: support
        self.assertGreater(e["age"], 30)
        self.assertTrue(abs(e["close"] - e["poc"]) <= 3 * e["atr"])

    def test_tests_and_alpha(self):
        evs = [{"i": 20 * k, "ts": T0 + 900 * 20 * k, "d": 1, "age": 200 if k % 2 else 10,
                "recency_rank": 1 if k % 2 == 0 else 3, "volume_rank": 1 + (k % 12),
                "ret_4": 0.001 * (k % 3), "ret_8": 0.0, "ret_16": 0.001} for k in range(40)]
        rows = S.tests_for(evs, {4: 0.0, 8: 0.0, 16: 0.0})
        self.assertEqual([r[0] for r in rows], ["H11a", "H11b", "H12"] * 3)
        self.assertEqual(rows[0][2]["n1"], 20)
        self.assertAlmostEqual(S.ALPHA, 0.05 / 390)


class TestEtfDaily(unittest.TestCase):
    def test_trading_day_index_and_bar_restored(self):
        import poc_stack_etf as E
        import vwap_events as V
        with E.trading_days():
            self.assertEqual(V.BAR, 86400)
            idx = [E.BASE + k * 86400 for k in range(5)]
            self.assertTrue(V.continuous(idx, 0, 4))            # Friday to Thursday is 4 trading days, no gap
        self.assertEqual(V.BAR, 900)
        self.assertAlmostEqual(E.ALPHA, 0.05 / 480)
        self.assertEqual(len(E.ETFS), 10)



class TestNasdaq(unittest.TestCase):
    def test_alpha_symbols_and_session_break(self):
        import poc_stack_nasdaq as Q
        import poc_events as P
        import vwap_nasdaq as N
        self.assertAlmostEqual(Q.ALPHA, 0.05 / 534)
        self.assertEqual(Q.SYMBOLS, ("QQQ", "AAPL", "GOOGL", "MSFT", "NVDA", "AMZN"))
        with N.five_minute_bars():                             # a range never spans the overnight gap
            n = 40
            ts = [k * 300 for k in range(20)] + [20 * 300 + 63000 + k * 300 for k in range(20)]
            h, l = [101.0] * n, [100.0] * n
            L = P.range_lengths(ts, h, l, [10.0] * n, [5.0] * n)
            self.assertEqual(L[19], 20)
            self.assertEqual(L[39], 20)                        # restarts after the gap, not 40



class TestHourly(unittest.TestCase):
    def test_alpha_pairs_and_bar_restored(self):
        import poc_stack_1h as Q
        import vwap_events as V
        self.assertAlmostEqual(Q.ALPHA, 0.05 / 552)
        self.assertEqual(Q.PAIRS, ("SOL-USD", "XRP-USD"))
        self.assertEqual(Q.REGS["P18.11"], (("BTC-USD", "ETH-USD"), 570, "_btceth"))
        with Q.hourly_bars():
            self.assertEqual(V.BAR, 3600)
        self.assertEqual(V.BAR, 900)


if __name__ == "__main__":
    unittest.main()
