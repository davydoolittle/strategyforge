"""
Tests for the P7.11 crash-risk panel (app/crash_risk.py): every zone edge as
specified, the 0-100 points mapping, publication lags and staleness, YoY,
breadth, the un-inverted badge and NEWORDER's percentile zones.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import crash_risk as C  # noqa: E402


def z(key, v, hist=None):
    return C.zone(key, v, C.spec(key, hist))


class TestZones(unittest.TestCase):
    def test_edges_as_specified(self):
        cases = {
            "t10y2y": [(0.51, "green"), (0.50, "yellow"), (0.0, "yellow"), (-0.01, "red")],
            "cape": [(21.9, "green"), (22.0, "yellow"), (32.0, "yellow"), (32.1, "red")],
            "breadth": [(-0.9, "green"), (-1.0, "yellow"), (-4.0, "yellow"), (-4.1, "red")],
            "hy_oas": [(3.4, "green"), (3.5, "yellow"), (5.0, "yellow"), (5.1, "red")],
            "funding": [(0.14, "green"), (0.15, "yellow"), (0.35, "yellow"), (0.36, "red")],
            "stlfsi4": [(-0.1, "green"), (0.0, "yellow"), (1.0, "yellow"), (1.1, "red")],
            "vix": [(17.9, "green"), (18.0, "yellow"), (28.0, "yellow"), (28.1, "red")],
            "sahm": [(0.29, "green"), (0.30, "yellow"), (0.49, "yellow"), (0.50, "red")],
        }
        for key, pairs in cases.items():
            for v, want in pairs:
                self.assertEqual(z(key, v), want, f"{key} {v}")

    def test_neworder_percentile_zones(self):
        hist = [(date(2000, 1, 1) + timedelta(days=31 * i), float(i)) for i in range(100)]   # values 0..99
        (g, r), (a0, a1) = C.neworder_zones(hist)
        self.assertEqual((g, r), (40.0, 20.0))
        self.assertEqual((z("neworder", 41.0, hist), z("neworder", 30.0, hist), z("neworder", 19.0, hist)),
                         ("green", "yellow", "red"))
        self.assertEqual((a0, a1), (90.0, 5.0))

    def test_weights(self):
        self.assertEqual({k for k, v in C.INDICATORS.items() if v[5] == 2}, {"hy_oas", "stlfsi4", "t10y2y", "sahm"})
        self.assertEqual(C.ORDER, ["t10y2y", "cape", "breadth", "neworder", "hy_oas", "funding", "stlfsi4", "vix", "sahm"])


class TestPoints(unittest.TestCase):
    def test_bands_and_clamps(self):
        sp = C.spec("vix")
        self.assertAlmostEqual(C.points("vix", 10.0, sp), 0.0)
        self.assertAlmostEqual(C.points("vix", 18.0, sp), 100 / 3)
        self.assertAlmostEqual(C.points("vix", 23.0, sp), 50.0)
        self.assertAlmostEqual(C.points("vix", 28.0, sp), 200 / 3)
        self.assertAlmostEqual(C.points("vix", 60.0, sp), 100.0)
        self.assertEqual((C.points("vix", 5.0, sp), C.points("vix", 90.0, sp)), (0.0, 100.0))   # clamped

    def test_low_is_bad_is_mirrored(self):
        sp = C.spec("t10y2y")
        self.assertAlmostEqual(C.points("t10y2y", 2.5, sp), 0.0)
        self.assertAlmostEqual(C.points("t10y2y", 0.25, sp), 50.0)
        self.assertAlmostEqual(C.points("t10y2y", -1.0, sp), 100.0)
        self.assertGreater(C.points("t10y2y", -0.5, sp), C.points("t10y2y", 0.1, sp))


class TestAsOf(unittest.TestCase):
    def test_publication_lag_and_staleness(self):
        hist = [(date(2026, 9, 1), 0.2), (date(2026, 10, 1), 0.4)]          # Sahm, monthly, lag 38 days
        self.assertEqual(C.as_of(hist, "sahm", date(2026, 11, 7))[0], 0.2)    # October not published yet
        self.assertEqual(C.as_of(hist, "sahm", date(2026, 11, 8))[0], 0.4)
        self.assertIsNone(C.as_of(hist, "sahm", date(2027, 3, 1))[0])         # older than its max age
        self.assertIsNone(C.as_of(hist, "sahm", date(2026, 9, 1))[0])         # nothing published yet

    def test_yoy_and_uninverted(self):
        m = [(date(2025, k, 1), 100.0) for k in range(1, 13)] + [(date(2026, 1, 1), 110.0)]
        (d, v), = C.yoy(m)
        self.assertEqual(d, date(2026, 1, 1))
        self.assertAlmostEqual(v, 10.0)
        d0 = date(2026, 6, 1)
        crossed = [(d0 + timedelta(days=i), -0.2 if i < 50 else 0.1) for i in range(100)]
        self.assertTrue(C.uninverted(crossed, d0 + timedelta(days=99)))
        self.assertFalse(C.uninverted(crossed, d0 + timedelta(days=200)))   # crossed more than 90 days ago
        always = [(d0 + timedelta(days=i), 0.3) for i in range(100)]
        self.assertFalse(C.uninverted(always, d0 + timedelta(days=99)))


class TestBreadth(unittest.TestCase):
    def test_ratio_change(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, close REAL)")
        for i in range(130):
            ts = 1_700_000_000 + i * 86400
            conn.execute("INSERT INTO candles VALUES ('SPY', ?, 100)", (ts,))
            conn.execute("INSERT INTO candles VALUES ('RSP', ?, ?)", (ts, 50.0 if i < 126 else 47.0))
        b = C.breadth(conn)
        self.assertAlmostEqual(b[-1][1], -6.0)                                # (47/100)/(50/100) - 1


if __name__ == "__main__":
    unittest.main()
