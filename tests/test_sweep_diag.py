"""
Tests for P19.0 (sweep_diag.py, engine cfg["swing_stop"]; RESEARCH_BACKLOG B18):
the four stop-bar kinds, return to entry within k x hold, the swing stop's
distance and floor, no change without the key, and the autopsy panel's rows.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))

import engine  # noqa: E402
import sweep_diag as S  # noqa: E402
from test_squeeze import H, N_BARS, T0, candles_db, iso, loose  # noqa: E402


def series(n=40):
    ts = [T0 + H * k for k in range(n)]
    o, h, l, c = [100.0] * n, [101.0] * n, [99.0] * n, [100.0] * n
    return ts, o, h, l, c


class TestClassify(unittest.TestCase):
    def stop_at(self, low, close, after_high=100.0):
        ts, o, h, l, c = series()
        i = 30
        l[i], c[i] = low, close
        for j in range(i + 1, len(ts)):
            h[j] = after_high
        atr = [1.0] * len(ts)
        t = {"dir": "long", "entry": 100.5, "entry_ts": ts[26], "exit_ts": ts[i]}
        return S.classify({x: k for k, x in enumerate(ts)}, o, h, l, c, atr, t, H)

    def test_kinds(self):
        self.assertEqual(self.stop_at(99.0, 99.5)["kind"], "no_break")        # the 20-bar low is 99
        self.assertEqual(self.stop_at(98.8, 99.5)["kind"], "sweep")           # 0.2 ATR beyond, closed back
        self.assertEqual(self.stop_at(98.5, 99.5)["kind"], "deep_wick")       # 0.5 ATR beyond, closed back
        self.assertEqual(self.stop_at(98.8, 98.9)["kind"], "body_close")      # closed beyond

    def test_back_to_entry_windows(self):
        r = self.stop_at(98.8, 99.5)
        self.assertEqual((r["hold_bars"], r["back_1"], r["back_4"]), (4, 0, 0))
        ts, o, h, l, c = series()
        h[36] = 101.0                                      # entry 100.5 reached 6 bars after the stop bar
        t = {"dir": "long", "entry": 100.5, "entry_ts": ts[26], "exit_ts": ts[30]}
        for j in range(31, 40):
            h[j] = 101.0 if j == 36 else 100.0
        r = S.classify({x: k for k, x in enumerate(ts)}, o, h, l, c, [1.0] * 40, t, H)
        self.assertEqual((r["back_1"], r["back_2"], r["back_4"]), (0, 1, 1))


class TestSwingStop(unittest.TestCase):
    def setUp(self):
        self.conn = candles_db()
        self.addCleanup(self.conn.close)
        self.start, self.end = iso(T0 + 2500 * H), iso(T0 + (N_BARS - 1) * H)

    def test_no_key_no_change_and_wider_stops_with_it(self):
        a = engine.backtest(self.conn, "BTC-USD", loose(), self.start, self.end)
        b = engine.backtest(self.conn, "BTC-USD", loose(), self.start, self.end)
        self.assertEqual(a["trades"], b["trades"])
        v = engine.backtest(self.conn, "BTC-USD", {**loose(), "swing_stop": dict(S.SWING)}, self.start, self.end)
        self.assertNotEqual(a["trades"], v["trades"])
        ts, o, h, l, c, _ = engine.load_candles(self.conn, "BTC-USD", T0 + N_BARS * H, H)
        atr = engine.atr(h, l, c, loose()["atr_len"])
        idx = {t: k for k, t in enumerate(ts)}
        for t in v["trades"]:
            if t["reason"] != "stop":
                continue
            j = idx[t["signal_ts"]]
            lvl = (min(l[j - 19:j + 1]) - 0.5 * atr[j]) if t["dir"] == "long" else (max(h[j - 19:j + 1]) + 0.5 * atr[j])
            dist = max(abs(t["entry"] - lvl), 0.5 * atr[j]) if (lvl < t["entry"]) == (t["dir"] == "long") \
                else 0.5 * atr[j]
            stop = t["entry"] - dist if t["dir"] == "long" else t["entry"] + dist
            self.assertTrue(abs(t["exit"] - stop) < 1e-6 or (t["exit"] < stop if t["dir"] == "long" else t["exit"] > stop),
                            (t, stop))                   # filled at the stop, or worse on a gap / slippage

    def test_bad_key_is_refused(self):
        with self.assertRaises(ValueError):
            engine.backtest(self.conn, "BTC-USD", {**loose(), "swing_stop": {"n": 20}}, self.start, self.end)


class TestPanel(unittest.TestCase):
    def test_panel_reads_the_stored_rows(self):
        conn = sqlite3.connect(":memory:")
        self.assertIsNone(S.panel(conn))
        summ = [("core-btc-4027", "IS", {"stops": 1, "kinds": {k: 0 for k in S.KINDS}, "sweep_share": 0.0,
                                          "back": {"1": 0, "2": 0, "4": 1}, "incomplete": {}, "base": {}, "variant": {}})]
        row = {"strategy": "core-btc-4027", "window": "IS", "entry_ts": 1, "exit_ts": 2, "dir": "long",
               "hold_bars": 1, "back_1": 0, "back_2": 0, "back_4": 1, "kind": "sweep", "depth_atr": 0.1}
        S.write(conn, summ, [row])
        p = S.panel(conn)
        self.assertEqual([r["window"] for r in p["rows"]], ["IS"])
        self.assertIn("not a forward test", p["note"])


if __name__ == "__main__":
    unittest.main()
