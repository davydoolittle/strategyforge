"""
Tests for Phase 17 part C1 (V2_PROMPT 8m part C): the engine's optional exit
signals and time stop, the donchian and revert families (declared ranges,
playbox only, refused by the optimizer), the market groups, and the 26-week
promotion screen (one look, the declared rule, pushes).
"""

import os
import random
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import engine  # noqa: E402
import optimizer  # noqa: E402
import playbox as PB  # noqa: E402
import strategies  # noqa: E402
from strategies import revert as RV  # noqa: E402
from test_paper import H, T0, forge_db  # noqa: E402
from test_playbox import add_version, pb_db  # noqa: E402

DAY = 86400


def iso(ts):
    return PB.iso(ts)


class TestFamilies(unittest.TestCase):
    def test_declared_ranges(self):
        rng = random.Random(7)
        d, r = strategies.get("donchian"), strategies.get("revert")
        for _ in range(2000):
            a = d.sample_cfg(rng)
            self.assertTrue(10 <= a["entry_n"] <= 100 and 5 <= a["exit_m"] <= 50 and a["exit_m"] < a["entry_n"])
            self.assertTrue(1.5 <= a["stop_atr"] <= 4.0 and d.cfg_ok(a))
            b = r.sample_cfg(rng)
            self.assertTrue(5 <= b["z_len"] <= 50 and 1.5 <= b["z_entry"] <= 3.0 and 3 <= b["max_hold_bars"] <= 30)
            self.assertTrue(2.0 <= b["stop_atr"] <= 5.0 and r.cfg_ok(b))
            self.assertEqual((a["atr_len"], b["atr_len"]), (14, 14))
        self.assertIn("donchian", PB.FAMILIES)
        self.assertIn("revert", PB.FAMILIES)

    def test_optimizer_refuses_playbox_families(self):
        for fam in ("donchian", "revert"):
            with self.assertRaises(SystemExit) as e:
                optimizer.check_budget(None, "BTC-USD", "1h", fam, 10, 1)
            self.assertIn("playbox-only", str(e.exception))
            self.assertFalse(any(k[0] == fam for k in optimizer.DECLARED_BUDGETS))

    def test_zscores(self):
        z = RV.zscores([1, 2, 3, 4, 5], 5)
        self.assertEqual(z[:4], [None] * 4)
        self.assertAlmostEqual(z[4], (5 - 3) / (2 ** 0.5))
        self.assertIsNone(RV.zscores([2, 2, 2], 3)[2])                         # flat: no z


class TestEngineExits(unittest.TestCase):
    def setUp(self):
        self.conn = forge_db()

    def bt(self, cfg):
        return engine.backtest(self.conn, "BTC-USD", cfg, iso(T0 + 320 * H), iso(T0 + 2900 * H), 3600)

    def test_time_stop_and_z_exit(self):
        fam = strategies.get("revert")
        cfg = dict(fam.default_cfg(), z_len=10, z_entry=1.5, max_hold_bars=6, stop_atr=5.0)
        r = self.bt(cfg)
        reasons = {t["reason"] for t in r["trades"]}
        self.assertIn("time", reasons)
        self.assertIn("exit", reasons)
        ts, o, h, l, c, v = engine.load_candles(self.conn, "BTC-USD", T0 + 2900 * H, 3600)
        z = RV.zscores(c, 10)
        idx = {t: i for i, t in enumerate(ts)}
        for t in r["trades"]:
            if t["reason"] == "time":
                self.assertEqual(t["exit_ts"] - t["entry_ts"], 6 * H)            # out at the open 6 bars on
            if t["reason"] == "exit":
                zi = z[idx[t["exit_ts"]] - 1]                                    # decided on the previous close
                self.assertTrue(zi >= 0 if t["dir"] == "long" else zi <= 0)
            self.assertLessEqual(t["exit_ts"] - t["entry_ts"], 6 * H)

    def test_donchian_exit(self):
        fam = strategies.get("donchian")
        cfg = dict(fam.default_cfg(), entry_n=30, exit_m=10, stop_atr=4.0)
        r = self.bt(cfg)
        ts, o, h, l, c, v = engine.load_candles(self.conn, "BTC-USD", T0 + 2900 * H, 3600)
        idx = {t: i for i, t in enumerate(ts)}
        exits = [t for t in r["trades"] if t["reason"] == "exit"]
        self.assertTrue(exits)
        for t in exits:
            i = idx[t["exit_ts"]] - 1
            if t["dir"] == "long":
                self.assertLess(c[i], min(l[i - 10:i]))
            else:
                self.assertGreater(c[i], max(h[i - 10:i]))
            self.assertAlmostEqual(t["exit"], o[i + 1] - 5 * 0.01 if t["dir"] == "long" else o[i + 1] + 5 * 0.01)

    def test_other_families_untouched(self):
        cfg = dict(strategies.get("core").default_cfg(), adx_threshold=0.0, min_rel_vol=0.0, max_dist_ema=1e9)
        r = self.bt(cfg)
        self.assertFalse({t["reason"] for t in r["trades"]} & {"exit", "time"})
        self.assertFalse(hasattr(strategies.get("core"), "exit_signals"))


def rising(n_days, n_trades=25, drift=0.2, bench=0.0, seed=3):
    rng = random.Random(seed)
    out, tot = [], 0.0
    for d in range(n_days):
        tot += drift + rng.gauss(0, 0.1)
        out.append((f"d{d}", tot, tot, bench, n_trades))
    return out


class TestScreen(unittest.TestCase):
    def setUp(self):
        self.conn = pb_db()
        self.pushes = []
        self.freeze = T0 + 100 * H

    def notify(self, ok=True):
        def f(title, msg):
            self.pushes.append(msg)
            return ok
        return f

    def run_screen(self, through_days, path, ok=True):
        with mock.patch.object(PB, "last_closed", lambda conn, grp="crypto": self.freeze + through_days * DAY), \
                mock.patch.object(PB, "forward_path", lambda conn, v, through: path), \
                mock.patch.object(PB, "marked_path", lambda conn, v, through: [(p[0], p[1], p[3]) for p in path]):
            return PB.screen_pass(self.conn, "crypto", notify=self.notify(ok), log=lambda m: None)

    def test_one_look_at_26_weeks_and_push(self):
        add_version(self.conn, 1, self.freeze)
        self.assertEqual(self.run_screen(181, rising(182)), [])                  # not yet
        rows = self.run_screen(182, rising(182))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["eligible"], 1)
        self.assertEqual(rows[0]["look_day"], PB.day_of(self.freeze + 182 * DAY))
        self.assertEqual(self.pushes, ["playbox eligible: v1 crypto — human decision needed"])
        self.assertEqual(self.run_screen(300, rising(182, drift=-1)), [])        # never looked at again
        self.assertEqual(self.conn.execute("SELECT eligible, notified FROM playbox_screen").fetchone(), (1, 1))
        self.assertEqual(len(self.pushes), 1)

    def test_look_uses_exactly_182_days(self):
        add_version(self.conn, 1, self.freeze)
        seen = []
        with mock.patch.object(PB, "last_closed", lambda conn, grp="crypto": self.freeze + 400 * DAY), \
                mock.patch.object(PB, "forward_path", lambda conn, v, through: seen.append(through) or rising(182)), \
                mock.patch.object(PB, "marked_path", lambda conn, v, through: seen.append(through) or
                                  [(p[0], p[1], p[3]) for p in rising(182)]):
            PB.screen_pass(self.conn, "crypto", notify=self.notify(), log=lambda m: None)
        self.assertEqual(seen, [self.freeze + 182 * DAY] * 2)

    def test_rule(self):
        cases = {"few trades": (rising(182, n_trades=19), "19 trades < 20"),
                 "below hold": (rising(182, drift=0.2, bench=1e6), "not above hold"),
                 "noise": (rising(182, drift=0.0, seed=5), "PSR")}
        for vid, (name, (path, want)) in enumerate(cases.items(), start=1):
            add_version(self.conn, vid, self.freeze)
        for vid, (name, (path, want)) in enumerate(cases.items(), start=1):
            with mock.patch.object(PB, "live_versions",
                                   lambda conn, grp=None, vid=vid: [PB.version(conn, vid)]):
                rows = self.run_screen(182, path)
            self.assertEqual(rows[0]["eligible"], 0, name)
            self.assertIn(want, rows[0]["reason"], name)
        self.assertEqual(self.pushes, [])

    def test_push_retried_and_retired_never_looked_at(self):
        add_version(self.conn, 1, self.freeze)
        add_version(self.conn, 2, self.freeze, status="retired")
        self.run_screen(182, rising(182), ok=False)
        self.assertEqual(self.conn.execute("SELECT version_id, notified FROM playbox_screen").fetchall(), [(1, 0)])
        self.run_screen(183, rising(182), ok=True)
        self.assertEqual(self.conn.execute("SELECT notified FROM playbox_screen").fetchone(), (1,))
        self.assertEqual(len(self.pushes), 2)

    def test_psr_helpers(self):
        path = [("a", 0.0, 0.0), ("b", 1.0, 0.5), ("c", 1.0, 0.5)]
        ex = PB.excess_returns(path)
        self.assertAlmostEqual(ex[1], 0.01 - 0.005)
        self.assertAlmostEqual(ex[2], 0.0)
        self.assertEqual(PB.psr_of([0.0] * 10), (None, None))
        sr, psr = PB.psr_of([0.01, 0.02, 0.015, 0.012, 0.018] * 20)
        self.assertGreater(psr, 0.99)

    def test_marked_path_values_open_trades_daily_on_market_days(self):
        # one long trade: entry day 1 at 100, exit day 3 at 103 (+30 on qty 10); market days 0, 1, 3 (2 is a holiday)
        f = self.freeze // DAY * DAY
        v = {"kind": "single", "pair": "SPY", "tf": "1d", "freeze_ts": f, "hist_start_ts": f - 400 * DAY,
             "cfg_json": '{"initial_capital": 1000}'}
        trade = {"signal_ts": f, "entry_ts": f + DAY, "exit_ts": f + 3 * DAY + 10, "dir": "long", "qty": 10,
                 "entry": 100.0, "pnl": 30.0}
        closes = {0: 100.0, 1: 101.0, 2: 101.0, 3: 103.0, 4: 104.0}
        with mock.patch.object(PB, "run", lambda *a: {"trades": [trade], "open_position": None}), \
                mock.patch.object(PB, "close_at", lambda conn, pair, ts, tf=None: closes[(ts - f) // DAY]), \
                mock.patch.object(PB, "bar_days", lambda conn, pair, tf, lo, hi: {f // DAY + k for k in (0, 1, 3, 4)}):
            path = PB.marked_path(self.conn, v, f + 4 * DAY + 100)
        self.assertEqual([round(p[1], 6) for p in path], [0.0, 1.0, 3.0, 3.0])          # day 1 marked, not 0
        self.assertEqual([round(p[2], 6) for p in path], [0.0, 1.0, 3.0, 4.0])
        self.assertEqual(len(path), 4)                                                    # the holiday is skipped

    def test_bar_days_crypto_every_day(self):
        self.assertEqual(PB.bar_days(self.conn, "BTC-USD", "1h", 0, 3 * DAY), {0, 1, 2, 3})

    def test_screen_table_is_fenced(self):
        import sqlite3
        self.conn.execute("INSERT INTO playbox_screen (version_id, grp) VALUES (9, 'etf')")
        with self.assertRaises(sqlite3.DatabaseError):
            self.conn.execute("DELETE FROM playbox_screen")


class TestGroups(unittest.TestCase):
    def test_groups_declared(self):
        self.assertEqual(PB.g_pairs("etf"), ("SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "UUP"))
        self.assertEqual(PB.g_tfs("etf"), ("1d",))
        self.assertEqual((PB.g_hist("etf"), PB.g_hist("crypto")), (3650, 3 * 365))
        self.assertEqual(PB.g_tfs("crypto"), ("1d", "1h", "4h"))
        self.assertEqual(PB.round_key("crypto", "2027-01-03"), "2027-01-03")
        self.assertEqual(PB.round_key("etf", "2027-01-03"), "2027-01-03 etf")
        self.assertNotEqual(PB.seed_for("2027-01-03"), PB.seed_for("2027-01-03 etf"))
        self.assertEqual(PB.group_of_pair("TLT"), "etf")
        self.assertEqual(PB.group_of_pair("BTC-USD"), "crypto")

    def test_etf_freeze_is_end_of_common_day(self):
        conn = forge_db()                                                        # plain: the fence refuses candles
        for k, sym in enumerate(PB.g_pairs("etf")):
            for d in range(3 + (k == 0)):                                       # SPY one day ahead of the rest
                conn.execute("INSERT INTO candles VALUES (?, ?, 1, 1, 1, 1, 1)", (sym, T0 + d * DAY))
        self.assertEqual(PB.last_closed(conn, "etf"), T0 + 2 * DAY + DAY - 1)
        conn2 = forge_db()
        conn2.execute("INSERT INTO candles VALUES ('SPY', ?, 1, 1, 1, 1, 1)", (T0,))
        self.assertIsNone(PB.last_closed(conn2, "etf"))                           # an ETF with no bars: no freeze

    def test_live_versions_and_slots_by_group(self):
        conn = pb_db()
        add_version(conn, 1, T0)
        add_version(conn, 2, T0)
        conn.execute("UPDATE playbox_versions SET grp='etf' WHERE id=2")
        conn.commit()
        self.assertEqual([v["id"] for v in PB.live_versions(conn, "crypto")], [1])
        self.assertEqual([v["id"] for v in PB.live_versions(conn, "etf")], [2])
        self.assertEqual(len(PB.live_versions(conn)), 2)
        with mock.patch.object(PB, "MAX_LIVE", 1):
            latest = {1: {"total_pct": -5, "bench_pct": 0}, 2: {"total_pct": -9, "bench_pct": 0}}
            gone = PB.make_room(conn, latest, T0 + 60 * DAY, "2027-01-01", log=lambda m: None, grp="etf")
        self.assertEqual(gone, 2)                                                 # never the other group's
        self.assertEqual(PB.version(conn, 1)["status"], "live")

    def test_old_rows_default_to_crypto(self):
        conn = pb_db()
        add_version(conn, 1, T0)
        self.assertEqual(PB.version(conn, 1)["grp"], "crypto")


if __name__ == "__main__":
    unittest.main()
