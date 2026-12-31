"""
Tests for Phase 21's evaluator (V2_PROMPT 8q, B25), on hand-built sessions
with known answers.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import orb_qqq as O  # noqa: E402


def times():
    out, h, m = [], 9, 30
    while (h, m) <= (15, 55):
        out.append((h, m))
        m += 5
        if m == 60:
            h, m = h + 1, 0
    return out


def session(first=(100, 101, 99.5, 100.5, 1000), path=None, drop=()):
    """78 bars. first: the 09:30 bar (o, h, l, c, v). path: {(h, m): (o, h, l, c)}; other bars flat at 100.5."""
    bars = []
    for hm in times():
        if hm in drop:
            continue
        if hm == (9, 30):
            bars.append((9, 30, *first))
        else:
            o, h, l, c = (path or {}).get(hm, (100.5, 100.6, 100.4, 100.5))
            bars.append((*hm, o, h, l, c, 500))
    return bars


class TestSessionRule(unittest.TestCase):
    def test_direction_and_flat(self):
        self.assertIsNone(O.session_trade(session(first=(100, 101, 99.5, 100, 1000)), 500))  # close == open
        up = session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)})
        t = O.session_trade(up, 500)
        self.assertEqual((t["dir"], t["entry"], t["stop"], t["how"]), (1, 101, 99.5, "time"))
        self.assertEqual(t["exit"], 100.5)                                          # the 15:55 bar's open
        down = session(first=(100, 101, 99.5, 99.8, 1000), path={(10, 0): (99.8, 99.9, 99.4, 99.5)})
        t = O.session_trade(down, 500)
        self.assertEqual((t["dir"], t["entry"], t["stop"]), (-1, 99.5, 101))

    def test_volume_filter(self):
        s = session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)})
        self.assertIsNotNone(O.session_trade(s, 1000))                             # equal to the mean passes
        self.assertIsNone(O.session_trade(s, 1000.01))

    def test_cutoff_1125(self):
        late = session(path={(11, 30): (100.5, 101.5, 100.4, 101.2)})
        self.assertIsNone(O.session_trade(late, 500))
        last = session(path={(11, 25): (100.5, 101.5, 100.4, 101.2)})
        self.assertEqual(O.session_trade(last, 500)["entry"], 101)

    def test_gap_fills(self):
        t = O.session_trade(session(path={(9, 35): (101.4, 101.6, 101.3, 101.5)}), 500)
        self.assertEqual(t["entry"], 101.4)                                         # opened above H: fill at the open
        t = O.session_trade(session(path={(9, 35): (100.5, 101.2, 100.4, 101.1),
                                          (10, 0): (99.0, 99.2, 98.8, 99.0)}), 500)
        self.assertEqual((t["how"], t["exit"]), ("stop", 99.0))                     # gapped through the stop: the open
        t = O.session_trade(session(path={(9, 35): (100.5, 101.2, 100.4, 101.1),
                                          (10, 0): (100.0, 100.1, 99.4, 99.6)}), 500)
        self.assertEqual((t["how"], t["exit"]), ("stop", 99.5))

    def test_same_bar_worst_case(self):
        t = O.session_trade(session(path={(9, 40): (100.5, 101.3, 99.4, 100.8)}), 500)
        self.assertEqual((t["entry"], t["exit"], t["how"]), (101, 99.5, "stop"))

    def test_stop_not_checked_on_exit_bar(self):
        t = O.session_trade(session(path={(9, 35): (100.5, 101.2, 100.4, 101.1),
                                          (15, 55): (100.5, 100.6, 90.0, 95.0)}), 500)
        self.assertEqual((t["how"], t["exit"]), ("time", 100.5))

    def test_missing_bars(self):
        self.assertIsNone(O.session_trade(session(drop=((15, 55),)), 500))
        self.assertIsNone(O.session_trade(session(drop=((9, 30),)), 500))

    def test_costs(self):
        t = O.session_trade(session(path={(9, 40): (100.5, 101.3, 99.4, 100.8)}), 500)
        self.assertEqual((t["entry_cost"], t["exit_cost"]), (2e-4, 2e-4))
        t = O.session_trade(session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)}), 500)
        self.assertEqual((t["entry_cost"], t["exit_cost"]), (2e-4, 1e-4))
        t = O.session_trade(session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)}), 500, cost_x=2.0)
        self.assertEqual((t["entry_cost"], t["exit_cost"]), (4e-4, 2e-4))


class TestSizing(unittest.TestCase):
    def test_risk_and_cap(self):
        t = {"entry": 101.0, "stop": 99.5}
        self.assertAlmostEqual(O.size(1000.0, t), 0.01 * 1000 / 1.5)
        tight = {"entry": 100.0, "stop": 99.99}                                   # 1 % risk would be 10x notional
        self.assertAlmostEqual(O.size(1000.0, tight), 4 * 1000 / 100.0)


def days(n, start=date(2018, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


class TestSimulate(unittest.TestCase):
    def test_first_14_sessions_skip_and_early_close(self):
        win = session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)})
        ds = days(20)
        sessions = {d: win for d in ds}
        early = ds[16]
        orig = O.EARLY_CLOSE
        O.EARLY_CLOSE = frozenset({early})
        try:
            rets, trades, skipped = O.simulate(sessions)
        finally:
            O.EARLY_CLOSE = orig
        self.assertEqual(len(rets), 20)
        self.assertEqual([t["day"] for t in trades], [d.isoformat() for d in ds[14:] if d != early])
        self.assertEqual(skipped["early_close"], 1)
        self.assertTrue(all(r == 0 for _, r in rets[:14]))

    def test_returns_with_costs(self):
        win = session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)})                # long 101 -> 100.5, a loss
        sessions = {d: win for d in days(15)}
        rets, trades, _ = O.simulate(sessions)
        q = 0.01 / 1.5
        want = q * (100.5 - 101) - q * (101 * 2e-4 + 100.5 * 1e-4)
        self.assertAlmostEqual(rets[-1][1], want)
        self.assertAlmostEqual(trades[0]["R"], want / (q * 1.5))

    def test_sides_filter(self):
        win = session(path={(10, 0): (100.5, 101.2, 100.4, 101.1)})
        sessions = {d: win for d in days(16)}
        self.assertEqual(len(O.simulate(sessions, sides=(-1,))[1]), 0)
        self.assertEqual(len(O.simulate(sessions, sides=(1,))[1]), 2)


class TestVerdict(unittest.TestCase):
    def series(self, n, f):
        return [(d, f(k, d)) for k, d in enumerate(days(n, date(2016, 1, 4)))]

    def test_not_testable_below_300(self):
        rets = self.series(400, lambda k, d: 0.001 + (k % 3) * 1e-4)
        self.assertEqual(O.verdict(rets, [{}] * 299)["verdict"], "NOT TESTABLE")
        self.assertEqual(O.verdict(rets, [{}] * 300)["verdict"], "PASS")

    def test_both_conditions(self):
        good_late = self.series(2000, lambda k, d: (0.002 + (k % 3) * 1e-4) if d.year >= 2020 else (-0.0001 * (k % 2)))
        v = O.verdict(good_late, [{}] * 500)
        self.assertTrue(v["cond1_psr_ge_095"])
        self.assertFalse(v["cond2_h1_mean_gt_0"])
        self.assertEqual(v["verdict"], "FAIL")
        noise = self.series(2000, lambda k, d: 0.001 if k % 2 else -0.001)
        self.assertEqual(O.verdict(noise, [{}] * 500)["verdict"], "FAIL")


class TestRunOnce(unittest.TestCase):
    def test_second_run_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "r.json")
            with open(out, "w") as f:
                json.dump({}, f)
            with self.assertRaises(SystemExit):
                O.run(None, out=out)

    def test_declared_constants(self):
        self.assertEqual((O.SYMBOL, O.FIRST, O.LAST), ("QQQ", date(2016, 1, 4), date(2026, 12, 29)))
        self.assertEqual((O.VOL_LOOKBACK, O.LIVE_TO, O.EXIT_BAR, O.RISK, O.MAX_NOTIONAL), (14, (11, 25), (15, 55), 0.01, 4.0))
        self.assertEqual((O.STOP_FILL_BP, O.EXIT_BP, O.MIN_TRADES, O.PSR_BAR), (2.0, 1.0, 300, 0.95))
        self.assertEqual(len(O.EARLY_CLOSE), 23)
        self.assertTrue(all(d.weekday() < 5 for d in O.EARLY_CLOSE))

    def test_never_writes_forge_db(self):
        with open(O.__file__) as f:
            src = f.read()
        for word in ("INSERT", "UPDATE", "DELETE", "forge_db", "main.DB_PATH"):
            self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
