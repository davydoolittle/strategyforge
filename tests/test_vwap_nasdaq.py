"""
Tests for P18.4 (vwap_nasdaq.py, eq_bars_5m.py; RESEARCH_BACKLOG B14): the
regular-hours session, the 5-minute bar restored after a run, outcomes cut at
the close, the month fetch (SIP, split-adjusted, regular hours only), and the gate.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import eq_bars_5m as Q  # noqa: E402
import vwap_events as V  # noqa: E402
import vwap_nasdaq as N  # noqa: E402

OPEN = int(datetime(2026, 7, 6, 13, 30, tzinfo=timezone.utc).timestamp())     # 09:30 New York in summer


def session(start, closes):
    ts = [start + 300 * k for k in range(len(closes))]
    o = [closes[0]] + closes[:-1]
    return ts, o, [max(a, b) + 0.5 for a, b in zip(o, closes)], [min(a, b) - 0.5 for a, b in zip(o, closes)], \
        list(closes), [1.0] * len(closes)


class TestNasdaq(unittest.TestCase):
    def test_rth_session_is_the_day(self):
        self.assertEqual(V.session_start(OPEN + 6 * 3600, "rth"), OPEN)
        winter = int(datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc).timestamp())
        self.assertEqual(V.session_start(winter + 3600, "rth"), winter)

    def test_bar_is_restored_and_outcomes_stop_at_the_close(self):
        closes = [100 + 0.2 * k for k in range(20)] + [106, 108, 110, 112, 114, 116, 118] + \
                 [115, 111, 107, 105.5] + [107 + k for k in range(47)]          # 78 bars, one session
        day1 = session(OPEN, closes)
        day2 = session(OPEN + 86400, closes)
        s = tuple(a + b for a, b in zip(day1, day2))
        with N.five_minute_bars():
            self.assertEqual(V.BAR, 300)
            ev, tb = V.scan(*s, "rth", lo=s[0][0], hi=s[0][-1])
        self.assertEqual(V.BAR, 900)
        self.assertGreaterEqual(len(ev), 2)
        self.assertTrue(all(e["ret_16"] is None or e["i"] % 78 + 16 < 78 for e in ev))
        late = [e for e in ev if e["i"] % 78 + 4 >= 78]
        self.assertTrue(all(e["ret_4"] is None for e in late))

    def test_month_fetch_keeps_regular_hours_from_sip(self):
        seen = []

        def get(url, headers):
            q = parse_qs(urlparse(url).query)
            seen.append(q)
            t = lambda h, m: datetime(2026, 7, 6, h, m, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return {"bars": {"QQQ": [{"t": t(13, 25), "o": 1, "h": 1, "l": 1, "c": 1, "v": 1},
                                     {"t": t(13, 30), "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 9},
                                     {"t": t(19, 55), "o": 1, "h": 1, "l": 1, "c": 1, "v": 1},
                                     {"t": t(20, 0), "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]},
                    "next_page_token": None}
        rows = Q.fetch_month("QQQ", 2026, 7, {}, get=get, sleep=lambda s: None)
        self.assertEqual([r[1] for r in rows], [OPEN, OPEN + 6 * 3600 + 25 * 60])
        self.assertEqual((seen[0]["feed"], seen[0]["adjustment"], seen[0]["timeframe"]), (["sip"], ["split"], ["5Min"]))

    def test_gate_needs_qqq_and_three_stocks(self):
        def row(sym, stat, ok):
            return (sym, "all", "H1", 8, {"stat": stat}, ok)
        rows = [row("QQQ", 4.0, True)] + [row(s, 1.0, False) for s in ("AAPL", "MSFT", "NVDA")] + \
               [row(s, -1.0, False) for s in ("GOOGL", "AMZN")]
        self.assertEqual(N.gate(rows), {("all", 8): True})
        rows[3] = row("NVDA", -0.1, False)
        self.assertEqual(N.gate(rows), {("all", 8): False})
        self.assertEqual(N.gate([row("QQQ", 4.0, False)]), {})
        self.assertAlmostEqual(N.ALPHA, 0.05 / 300)


if __name__ == "__main__":
    unittest.main()
