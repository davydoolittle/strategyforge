"""
Tests for P9.5's trade windows (app/trade_windows.py): price measures, the
POSITION and SWING rules, arrows judged against the rule, projections, the
earnings flag, floors and stored gap history.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import trade_windows as TW  # noqa: E402


def rising_bars(n=300, start=100.0, step=1.002, vol=1e6):
    from datetime import timedelta
    d, out, px = date(2025, 1, 1), [], start
    while len(out) < n:
        if d.weekday() < 5:
            nxt = px * step
            out.append((d.isoformat(), px, nxt * 1.01, px * 0.99, nxt, vol))
            px = nxt
        d += timedelta(days=1)
    return out


class TestPrice(unittest.TestCase):
    def test_state_and_swing_pass(self):
        b = rising_bars()
        p = TW.price_state(b, len(b) - 1, spy=rising_bars(step=1.0005))
        self.assertGreater(p["close"], p["sma50"])
        self.assertGreater(p["sma50"], p["sma150"])
        self.assertGreater(p["rs"], 1.0)
        self.assertEqual(p["downvol"], 0)
        rules = TW.swing_rules(p, rs_cut=1.0, rs_pct=95.0)
        self.assertTrue(all(v[2] >= 0 for v in rules.values()), rules)
        self.assertIsNone(TW.price_state(b, 200))                   # under 252 sessions

    def test_falling_fails_and_dollar_volume(self):
        b = rising_bars(step=0.998, vol=10.0)
        p = TW.price_state(b, len(b) - 1)
        self.assertLess(TW.swing_rules(p, 1.0, 10.0)["S1"][2], 0)
        self.assertLess(p["dv50"], TW.DV_FLOOR)


class TestPosition(unittest.TestCase):
    def f(self, **kw):
        base = {"rev_up3": True, "rev_down2": False, "cagr3": 0.12, "net_margin": 0.15, "ni": 100.0, "cfo": 120.0,
                "debt": 150.0, "debt_ni": 1.5, "pe": 15.0, "pe5": 20.0, "fcf_yield": 0.05, "revs": [1, 2, 3, 4]}
        base.update(kw)
        return base

    MED = {"cagr3": 0.08, "net_margin": 0.10, "pe": 18.0}

    def test_all_five_pass(self):
        r = TW.position_rules(self.f(), self.MED, "2834")
        self.assertTrue(all(v[2] >= 0 for v in r.values()))

    def test_each_rule_can_fail(self):
        self.assertIsNone(TW.position_rules(self.f(rev_up3=False), self.MED, "2834")["P1"][2])
        self.assertIn("excluded", TW.position_rules(self.f(rev_down2=True), self.MED, "2834")["P1"][3])
        self.assertLess(TW.position_rules(self.f(net_margin=0.08), self.MED, "2834")["P2"][2], 0)
        self.assertLess(TW.position_rules(self.f(net_margin=0.09), {**self.MED, "net_margin": 0.05}, "7372")["P2"][2], 0)  # tech floor 10%
        self.assertLess(TW.position_rules(self.f(debt_ni=4.0), self.MED, "2834")["P3"][2], 0)
        self.assertIsNone(TW.position_rules(self.f(debt_ni=None, ni=-5.0), self.MED, "2834")["P3"][2])
        self.assertLess(TW.position_rules(self.f(cfo=90.0), self.MED, "2834")["P4"][2], 0)
        self.assertLess(TW.position_rules(self.f(pe=19.0), self.MED, "2834")["P5"][2], 0)    # above the sector median
        self.assertLess(TW.position_rules(self.f(pe=16.0, pe5=14.0), self.MED, "2834")["P5"][2], 0)  # above its own average


class TestArrows(unittest.TestCase):
    def test_direction_is_judged_against_the_rule(self):
        self.assertEqual(TW.arrow(-0.10, -0.20), "up")            # a P/E falling toward the bar: slack rises
        self.assertEqual(TW.arrow(-0.20, -0.10), "down")
        self.assertEqual(TW.arrow(-0.200, -0.2015), "flat")       # within 1% of the gap
        self.assertIsNone(TW.arrow(None, 0.1))
        # P/E rule, falling P/E: the value drops, the slack rises -> green
        hi = TW.position_rules({"rev_up3": True, "rev_down2": False, "cagr3": 0.1, "net_margin": 0.2, "ni": 1.0,
                                "cfo": 2.0, "debt_ni": 1.0, "pe": 30.0, "pe5": 40.0}, {"cagr3": 0.0, "net_margin": 0.0, "pe": 25.0}, "2834")
        lo = TW.position_rules({"rev_up3": True, "rev_down2": False, "cagr3": 0.1, "net_margin": 0.2, "ni": 1.0,
                                "cfo": 2.0, "debt_ni": 1.0, "pe": 27.0, "pe5": 40.0}, {"cagr3": 0.0, "net_margin": 0.0, "pe": 25.0}, "2834")
        self.assertEqual(TW.arrow(lo["P5"][2], hi["P5"][2]), "up")

    def test_projection(self):
        self.assertEqual(TW.projection(-0.10, -0.15, "price"), {"sessions": 10})
        self.assertIsNone(TW.projection(-0.10, -0.101, "price"))   # too slow: over 60 sessions
        self.assertIsNone(TW.projection(-0.10, -0.05, "price"))    # moving away
        self.assertEqual(TW.projection(-0.10, -0.20, "filing"), {"quarters": 1.0})
        self.assertIsNone(TW.projection(-0.30, -0.40, "filing"))   # 3 quarters: omitted
        self.assertIsNone(TW.projection(0.10, 0.05, "price"))      # already passing


class TestEarningsAndStore(unittest.TestCase):
    def test_earnings_flag(self):
        self.assertTrue(TW.earnings_soon(["2025-12-05"], date(2026, 11, 29))["flag"])    # 6 days ahead
        self.assertTrue(TW.earnings_soon(["2025-11-27"], date(2026, 11, 29))["flag"])    # within the 3-day slack
        self.assertFalse(TW.earnings_soon(["2025-12-20"], date(2026, 11, 29))["flag"])

    def test_store_keeps_gap_history_per_close(self):
        conn = sqlite3.connect(":memory:")
        rule = {"value": 1.0, "threshold": 2.0, "slack": -0.5, "cmp_slack": -0.6, "cmp_date": "2026-11-20",
                "arrow": "up", "pass": False}
        rows = [{"window": "swing", "ticker": "X", "eligible": True, "passed": 4, "rules": {"S1": rule}}]
        TW.store(conn, "2026-11-27", rows)
        TW.store(conn, "2026-11-30", rows)
        TW.store(conn, "2026-11-30", rows)                          # a rerun replaces that close only
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM tw_gaps").fetchone()[0], 2)
        self.assertEqual(conn.execute("SELECT arrow FROM tw_gaps WHERE as_of='2026-11-27'").fetchone()[0], "up")

    def test_sector_warning(self):
        rows = [{"window": "swing", "rank": k, "sector": "36" if k <= 5 else str(20 + k)} for k in range(1, 11)]
        self.assertEqual(TW.sector_warning(rows, "swing"), {"36": 5})
        self.assertIsNone(TW.sector_warning(rows[:8], "position"))


def days(start, n):
    from datetime import timedelta
    d, out = date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


class TestBaskets(unittest.TestCase):
    def test_rebalance_days(self):
        cal = days("2026-11-27", 30)                                   # Fri 27 Nov onwards
        self.assertEqual(TW.rebalance_days(cal, "position")[:2], ["2026-11-27", "2026-12-01"])
        self.assertEqual(TW.rebalance_days(cal, "swing")[1:3], ["2026-11-30", "2026-12-07"])

    def test_fill_at_open_from_the_previous_close_list(self):
        cal = days("2026-11-27", 8)                                    # 27 Nov .. 8 Dec
        lists = {"2026-11-27": ["A", "B"], "2026-12-04": ["A"]}
        prices = {"A": {d: (10.0, 11.0) if d == "2026-11-30" else (11.0, 11.0) for d in cal},
                  "B": {d: (20.0, 20.0) for d in cal}}
        spy = {d: 100.0 + k for k, d in enumerate(cal)}
        navs, rebals, periods = TW.simulate_basket(cal, lists, prices, spy, "swing")
        nav = dict((d, n) for d, n, _, _ in navs)
        self.assertEqual(nav["2026-11-27"], 1.0)                       # inception: cash
        # Monday 30 Nov: half in A at 10 (closes 11), half in B at 20; slippage 5 bp on 100% traded
        v = 1.0 * (1 - TW.SLIPPAGE * 1.0)
        self.assertAlmostEqual(nav["2026-11-30"], v / 2 / 10 * 11 + v / 2)
        self.assertEqual(rebals[0][:3], ("2026-11-30", "2026-11-27", ["A", "B"]))
        self.assertAlmostEqual(rebals[0][3], 0.5)                      # one-way turnover of a full buy
        # Monday 7 Dec uses Friday 4 Dec's list: only A
        self.assertEqual(rebals[1][:3], ("2026-12-07", "2026-12-04", ["A"]))
        self.assertEqual([p[:3] for p in periods if p[0] == "B"], [("B", "2026-11-30", "2026-12-07")])
        self.assertAlmostEqual([p for p in periods if p[0] == "B"][0][3], 0.0)
        self.assertAlmostEqual(navs[-1][2], spy[cal[-1]] / spy["2026-11-27"])
        st = TW.basket_stats(navs, periods, rebals)
        self.assertEqual(st["inception"], "2026-11-27")
        self.assertEqual(st["rebalances"], 2)
        self.assertEqual(st["hit_rate"], 0.5)                          # A +10% (still held), B flat: not a hit

    def test_no_rebalance_on_a_day_without_stock_prices(self):
        import sqlite3 as _sq
        cal = days("2026-11-27", 2)                                    # Fri 27, Mon 30 Nov
        lists = {"2026-11-27": ["A"], "2026-11-30": ["A"]}
        prices = {"A": {d: (10.0, 10.0) for d in cal}}
        spy = {"2026-11-27": 100.0, "2026-11-30": 101.0, "2026-12-01": 102.0}   # SPY a day ahead
        navs, rebals, _ = TW.simulate_basket(sorted({d for p in prices.values() for d in p}), lists, prices, spy, "position")
        self.assertEqual([n[0] for n in navs], cal)                    # 1 Dec not a basket day yet
        self.assertEqual(rebals, [])                                   # December's rebalance waits for its bars

    def test_empty_list_holds_cash(self):
        cal = days("2026-11-27", 6)
        navs, rebals, _ = TW.simulate_basket(cal, {"2026-11-27": []}, {}, {d: 1.0 for d in cal}, "swing")
        self.assertTrue(all(n == 1.0 for _, n, _, _ in navs))
        self.assertEqual(rebals[0][2], [])

    def test_label(self):
        self.assertEqual(TW.BASKET_LABEL.format(inception="2026-11-27"),
                         "paper basket, forward record from 2026-11-27; not a validated strategy")


if __name__ == "__main__":
    unittest.main()
