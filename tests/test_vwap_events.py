"""
Tests for P18.2 (vwap_events.py, V2_PROMPT 8n, RESEARCH_BACKLOG B12): ATR,
the US anchor across daylight time, session VWAP and sigma, the trend rule,
one hand-built event (type, ordinal, distance, outcomes), the abort, missing
bars, de-clustering, pooling, and the statistics against known values.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import math
import os
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import vwap_events as V  # noqa: E402

DAY = int(datetime(2025, 3, 3, tzinfo=timezone.utc).timestamp())     # a Monday, UTC midnight


def bars(closes, rng=0.5, vol=1.0, start=DAY):
    ts = [start + 900 * k for k in range(len(closes))]
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) + rng for a, b in zip(o, closes)]
    l = [min(a, b) - rng for a, b in zip(o, closes)]
    return ts, o, h, l, list(closes), [vol] * len(closes)


def utc_scan(series, **kw):
    ts, o, h, l, c, v = series
    return V.scan(ts, o, h, l, c, v, "utc", lo=ts[0], hi=ts[-1], **kw)


class TestPieces(unittest.TestCase):
    def test_atr_wilder(self):
        h, l, c = [2.0] * 20, [1.0] * 20, [1.5] * 20
        self.assertEqual(V.atr(h, l, c)[12], None)
        self.assertAlmostEqual(V.atr(h, l, c)[13], 1.0)
        h[14] = 3.0                                           # TR 2.0 on bar 14
        self.assertAlmostEqual(V.atr(h, l, c)[14], (13 + 2) / 14)

    def test_us_anchor_follows_new_york(self):
        self.assertEqual(datetime.fromtimestamp(V.us_anchor(date(2026, 1, 5)), timezone.utc).hour, 14)
        self.assertEqual(datetime.fromtimestamp(V.us_anchor(date(2026, 7, 6)), timezone.utc).hour, 13)
        a = V.us_anchor(date(2026, 7, 6))
        self.assertEqual(V.session_start(a, "us"), a)
        self.assertEqual(V.session_start(a - 900, "us"), V.us_anchor(date(2026, 7, 5)))
        self.assertEqual(V.session_start(DAY + 3600, "utc"), DAY)

    def test_vwap_and_sigma(self):
        ts, o, h, l, c, v = [DAY, DAY + 900], [1, 1], [3.0, 6.0], [0.0, 3.0], [0.0, 3.0], [1.0, 3.0]
        s = V.vwap_series(ts, h, l, c, v, "utc")
        self.assertAlmostEqual(s[0][2], 1.0)
        self.assertAlmostEqual(s[1][2], (1 * 1 + 4 * 3) / 4)
        self.assertAlmostEqual(s[1][3], math.sqrt((1 + 16 * 3) / 4 - (13 / 4) ** 2))

    def test_trend_rule(self):
        self.assertEqual(V.trend_state([1] * 12 + [-1] * 4), (1, 1))
        self.assertEqual(V.trend_state([1] * 11 + [-1] * 5), (0, 1))
        self.assertEqual(V.trend_state([1] * 6 + [-1] + [1] * 6 + [-1] + [1] * 2), (0, 4))
        self.assertEqual(V.trend_state([-1] * 13 + [1, -1, -1]), (-1, 2))


class TestEvents(unittest.TestCase):
    # 20 bars drifting up (trend state from bar 15), a run up to bar 26, a pullback to VWAP, then up again
    CLOSES = [100 + 0.2 * k for k in range(20)] + [106, 108, 110, 112, 114, 116, 118] + \
             [115, 111, 107, 105.5] + [107 + k for k in range(25)]

    def setUp(self):
        self.s = bars(self.CLOSES)
        self.ev, self.tb = utc_scan(self.s)

    def test_one_long_event_with_its_fields(self):
        ts, o, h, l, c, v = self.s
        self.assertEqual(len(self.ev), 1)
        e = self.ev[0]
        i = e["i"]
        vw = V.vwap_series(ts, h, l, c, v, "utc")
        a = V.atr(h, l, c)
        self.assertEqual(e["side"], "long")
        self.assertEqual(e["ordinal"], 1)
        self.assertLessEqual(l[i] - vw[i][2], 0.15 * a[i])
        self.assertGreater(l[i - 1] - vw[i - 1][2], 0.15 * a[i - 1])        # the first bar back in the zone
        self.assertEqual(e["type"], "touch" if l[i] <= vw[i][2] and c[i] >= vw[i][2] else
                         "near_miss" if l[i] > vw[i][2] else "penetration")
        mx = max((h[k] - vw[k][2]) / a[k] for k in range(15, i))
        self.assertAlmostEqual(e["distance_atr"], mx)
        self.assertGreaterEqual(e["distance_atr"], 1.0)
        for k in (4, 8, 16):
            self.assertAlmostEqual(e[f"ret_{k}"], c[i + k] / c[i] - 1)
        self.assertGreater(e["mfe_atr"], 0)
        self.assertTrue(all(i0 >= 15 for i0, _ in self.tb))                # the 16th bar of the session at the earliest

    def test_opposite_trend_aborts(self):
        closes = self.CLOSES[:27] + [100 - 2 * k for k in range(30)]          # straight down through VWAP
        ev, _ = utc_scan(bars(closes))
        self.assertTrue(all(e["side"] == "short" for e in ev) or not ev or ev[0]["type"] == "penetration")

    def test_missing_bar_drops_the_horizon(self):
        ts, o, h, l, c, v = self.s
        i = self.ev[0]["i"]
        cut = [k for k in range(len(ts)) if k != i + 6]
        s2 = tuple([x[k] for k in cut] for x in (ts, o, h, l, c, v))
        e = utc_scan(s2)[0][0]
        self.assertIsNotNone(e["ret_4"])
        self.assertIsNone(e["ret_8"])
        self.assertIsNone(e["mfe_atr"])


class TestUpDay(unittest.TestCase):
    def test_long_events_above_the_session_open_only(self):
        s = bars(TestEvents.CLOSES)
        ts, o, h, l, c, v = s
        ev, tb = utc_scan(s)
        op = V.session_opens(ts, o, h, l, c, v, "utc")
        self.assertEqual(set(op), {o[0]})
        short = dict(ev[0], d=-1, side="short")
        below = dict(ev[0], close=o[0] - 1)
        e2, t2 = V.up_day_filter(ts, o, h, l, c, v, "utc", ev + [short, below], tb + [(30, -1)])
        self.assertEqual(e2, ev)                                   # the long event above the open stays
        self.assertTrue(all(d == 1 and c[i] > o[0] for i, d in t2))
        self.assertAlmostEqual(V.ALPHA_UPDAY, 0.05 / 84)


class TestSampling(unittest.TestCase):
    def test_decluster_and_pool(self):
        ev = [{"ts": DAY + 900 * k, "d": 1, "anchor": "utc", "ret_4": 0.01} for k in (0, 2, 4, 9)]
        self.assertEqual([e["ts"] for e in V.decluster(ev, 4)], [DAY, DAY + 3600, DAY + 900 * 9])
        both = ev + [{"ts": DAY, "d": 1, "anchor": "us", "ret_4": 0.02}, {"ts": DAY, "d": -1, "anchor": "us", "ret_4": 0.0}]
        p = V.pooled(both)
        self.assertEqual(len(p), 5)
        self.assertEqual([e["anchor"] for e in p if e["ts"] == DAY and e["d"] == 1], ["utc"])


class TestStats(unittest.TestCase):
    def test_t_distribution(self):
        self.assertAlmostEqual(V.t_upper(2.0, 10), 0.036694, places=5)
        self.assertAlmostEqual(V.t_upper(-1.0, 5), 1 - 0.181609, places=5)
        self.assertAlmostEqual(V.t_upper(1.96, 1e6), 0.025, places=4)

    def test_welch(self):
        r = V.welch([1.0, 2.0, 3.0, 4.0], [0.0, 1.0, 2.0])
        self.assertAlmostEqual(r["stat"], 1.5 / math.sqrt(5 / 3 / 4 + 1 / 3), places=10)
        self.assertGreater(r["p"], 0)
        self.assertIsNone(V.welch([1.0], [1.0, 2.0])["p"])

    def test_spearman(self):
        rho, p = V.spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50])
        self.assertAlmostEqual(rho, 1.0)
        self.assertAlmostEqual(V.spearman([1, 2, 2, 3], [4, 3, 3, 1])[0], -1.0)
        self.assertAlmostEqual(V.ALPHA, 0.05 / 42)


if __name__ == "__main__":
    unittest.main()
