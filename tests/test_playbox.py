"""
Tests for Phase 17 part A, the playbox (playbox.py, V2_PROMPT 8m): the walls,
the weekly round (every trial kept, deterministic, restartable), forward
scoring only after the freeze, the fixed purge rule, the slot cap, the
"beats its predecessor" sign test, and the import wall.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import re
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import playbox as PB  # noqa: E402
from test_paper import H, N_BARS, T0, forge_db  # noqa: E402

# the synthetic 125-day test candles: 1h only (1d has no room for warmup), and the family that trades on them
SMALL = dict(HISTORY_DAYS=60, WARMUP_DAYS=20, MIN_TRADES=5, PAIRS=("BTC-USD",), TFS={"1h": 3600},
             FAMILIES=("smrt_v41",))
END = T0 + (N_BARS - 1) * H


def small():
    return mock.patch.multiple(PB, **SMALL)


def pb_db(cut=None):
    conn = forge_db()
    if cut is not None:
        conn.execute("DELETE FROM candles WHERE ts > ?", (cut,))
        conn.commit()
    PB.ensure_tables(conn)
    return PB.fenced(conn)


def add_version(conn, vid, freeze_ts, kind="single", status="live", members=None):
    conn.execute("INSERT INTO playbox_versions (id, round_date, trial, kind, family, pair, tf, cfg_json, members,"
                 " hist_start_ts, freeze_ts, status) VALUES (?, 'r', 0, ?, 'core', 'BTC-USD', '1h', '{}', ?, 0, ?, ?)",
                 (vid, kind, json.dumps(members) if members else None, freeze_ts, status))
    conn.commit()


class TestWalls(unittest.TestCase):
    def test_writes_only_to_playbox_tables_and_never_deletes(self):
        conn = pb_db()
        self.addCleanup(conn.close)
        conn.execute("INSERT INTO playbox_trials (round_date, trial) VALUES ('x', 1)")
        for sql in ("INSERT INTO candidates (pair) VALUES ('BTC-USD')",
                    "UPDATE strategies SET status='retired'",
                    "DELETE FROM playbox_trials",
                    "DELETE FROM candles",
                    "CREATE TABLE sneaky (x)",
                    "DROP TABLE playbox_trials",
                    "CREATE TABLE IF NOT EXISTS signals_log (x)",
                    "INSERT INTO paper_trades (side) VALUES ('long')"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                conn.execute(sql)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM playbox_trials").fetchone()[0], 1)

    def test_only_web_imports_it(self):
        app = os.path.join(os.path.dirname(__file__), "..", "app")
        for root, _, files in os.walk(app):
            for f in files:
                if f.endswith(".py") and f not in ("web.py", "playbox.py"):
                    with open(os.path.join(root, f)) as fh:
                        self.assertIsNone(re.search(r"^\s*(import playbox|from playbox)", fh.read(), re.M), f)

    def test_never_talks_to_the_bridge(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "playbox.py")) as f:
            src = f.read()
        self.assertNotIn("live_signals", src)
        self.assertNotIn("urllib", src)
        self.assertNotIn("bridge.env", src)


class TestRound(unittest.TestCase):
    def test_every_trial_is_kept_and_the_best_is_frozen(self):
        conn = pb_db()
        self.addCleanup(conn.close)
        with small():
            vid = PB.do_round(conn, now_ts=END + 600, log=lambda m: None, n_singles=12, n_combos=3)
        trials = conn.execute("SELECT trial, sharpe, note FROM playbox_trials ORDER BY trial").fetchall()
        self.assertEqual(len(trials), 15)
        self.assertTrue(all(n is not None for t, s, n in trials if s is None))     # each unscored says why
        scored = [(s, t) for t, s, _ in trials if s is not None]
        v = PB.version(conn, vid)
        self.assertEqual(v["trial"], max(scored)[1])
        self.assertEqual((v["status"], v["freeze_ts"], v["trials_round"]), ("live", END - H, 15))
        self.assertEqual(v["hist_start_ts"], END - H - 60 * 86400)
        self.assertTrue(all("2 needed" in n for t, s, n in trials if t >= 12))      # no combos without 2 live

    def test_deterministic_and_restartable(self):
        a, b = pb_db(), pb_db()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        with small():
            PB.do_round(a, now_ts=END + 600, log=lambda m: None, n_singles=8, n_combos=0)
            PB.do_round(b, now_ts=END + 600, log=lambda m: None, n_singles=8, n_combos=0)
            self.assertIsNone(PB.do_round(a, now_ts=END + 900, log=lambda m: None, n_singles=8, n_combos=0))
        q = "SELECT trial, family, pair, tf, cfg_json, sharpe FROM playbox_trials ORDER BY trial"
        self.assertEqual(a.execute(q).fetchall(), b.execute(q).fetchall())
        self.assertEqual(a.execute("SELECT COUNT(*) FROM playbox_versions").fetchone()[0], 1)

    def test_combinations_use_live_single_versions(self):
        conn = pb_db()
        self.addCleanup(conn.close)
        with small():
            PB.do_round(conn, now_ts=END - 30 * 86400, log=lambda m: None, n_singles=10, n_combos=0)
            PB.do_round(conn, now_ts=END - 20 * 86400, log=lambda m: None, n_singles=10, n_combos=0)
            rows = PB.trials_for(conn, "2099-01-01", END - H, PB.live_versions(conn), log=lambda m: None,
                                 n_singles=0, n_combos=4)
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(sorted(r["members"]) == [1, 2] for r in rows))


class TestForward(unittest.TestCase):
    def test_counts_only_trades_after_the_freeze(self):
        cut = END - 40 * 86400
        conn = pb_db(cut=cut)
        self.addCleanup(conn.close)
        full = forge_db()
        self.addCleanup(full.close)
        with small():
            vid = PB.do_round(conn, now_ts=cut + 600, log=lambda m: None, n_singles=12, n_combos=0)
            conn.set_authorizer(None)                    # the collector's part: new candles arrive
            for row in full.execute("SELECT * FROM candles WHERE ts > ?", (cut,)):
                conn.execute("INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, ?)", row)
            conn.commit()
            PB.fenced(conn)
            latest = PB.forward_pass(conn, log=lambda m: None)
            v = PB.version(conn, vid)
            r = PB.run(conn, v["pair"], v["tf"], json.loads(v["cfg_json"]), v["hist_start_ts"], END - H)
        fwd = [t for t in r["trades"] if t["signal_ts"] >= v["freeze_ts"] and t["exit_ts"] <= END - H]
        cap = json.loads(v["cfg_json"])["initial_capital"]
        rows = conn.execute("SELECT day, realised_pct, bench_pct FROM playbox_forward WHERE version_id=?"
                            " ORDER BY day", (vid,)).fetchall()
        self.assertEqual(rows[0][0], PB.day_of(cut - H))
        self.assertAlmostEqual(rows[-1][1], sum(t["pnl"] for t in fwd) / cap * 100)
        px0, px1 = PB.close_at(conn, "BTC-USD", cut - H), PB.close_at(conn, "BTC-USD", END - H)
        self.assertAlmostEqual(rows[-1][2], (px1 / px0 - 1) * 100)
        self.assertIn(vid, latest)

    def test_drawdown(self):
        self.assertAlmostEqual(PB.drawdown([("a", 0.0), ("b", 20.0), ("c", -10.0)]), 1 - 0.9 / 1.2)


class TestPurge(unittest.TestCase):
    def setUp(self):
        self.conn = pb_db()
        self.addCleanup(self.conn.close)
        self.now = END

    def check(self, vid, weeks_ago_checks, total, bench, n=12, dd=0.05, freeze_weeks=10):
        add_version(self.conn, vid, self.now - freeze_weeks * PB.WEEK)
        for k, below in enumerate(weeks_ago_checks):
            self.conn.execute("INSERT INTO playbox_checks VALUES (?, ?, 0, 0, 0, 0, 0, ?)",
                              (vid, f"2026-0{k + 1}-01", below))
        self.conn.commit()
        return {vid: {"total_pct": total, "bench_pct": bench, "n_trades": n, "dd": dd}}

    def test_four_checks_below_benchmark_and_zero_retire(self):
        latest = self.check(1, [1, 1, 1], total=-3.0, bench=2.0)
        self.assertEqual(PB.weekly_checks(self.conn, latest, self.now, "2026-12-27", log=lambda m: None), [1])
        v = PB.version(self.conn, 1)
        self.assertEqual(v["status"], "retired")
        self.assertIn("4 weekly checks in a row", v["retired_reason"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM playbox_checks WHERE version_id=1").fetchone()[0], 4)

    def test_not_retired_when_any_rule_is_short(self):
        cases = [dict(weeks_ago_checks=[1, 1], total=-3.0, bench=2.0),               # only 3 checks
                 dict(weeks_ago_checks=[1, 1, 1], total=1.0, bench=2.0),            # below hold, above zero
                 dict(weeks_ago_checks=[1, 1, 1], total=-3.0, bench=-5.0),          # below zero, above hold
                 dict(weeks_ago_checks=[1, 1, 1], total=-3.0, bench=2.0, n=9),      # too few trades
                 dict(weeks_ago_checks=[1, 1, 1], total=-3.0, bench=2.0, freeze_weeks=7)]
        for vid, kw in enumerate(cases, start=10):
            latest = self.check(vid, **kw)
            self.assertEqual(PB.weekly_checks(self.conn, latest, self.now, "2026-12-27", log=lambda m: None), [], kw)

    def test_drawdown_past_25_percent_retires_at_any_age(self):
        latest = self.check(2, [], total=5.0, bench=1.0, n=1, dd=0.26, freeze_weeks=1)
        self.assertEqual(PB.weekly_checks(self.conn, latest, self.now, "2026-12-27", log=lambda m: None), [2])

    def test_a_full_house_retires_the_weakest_old_version(self):
        latest = {}
        for vid in range(1, PB.MAX_LIVE + 1):
            add_version(self.conn, vid, self.now - (30 - vid) * PB.WEEK)
            latest[vid] = {"total_pct": float(vid), "bench_pct": 0.0, "n_trades": 1, "dd": 0.0}
        latest[3]["total_pct"] = -9.0
        latest[25]["total_pct"] = -50.0                               # worst, but only 5 weeks old
        self.assertEqual(PB.make_room(self.conn, latest, self.now, "d", log=lambda m: None), 3)
        self.assertEqual(len(PB.live_versions(self.conn)), PB.MAX_LIVE - 1)


class TestImproving(unittest.TestCase):
    def test_versions_against_their_predecessor(self):
        conn = pb_db()
        self.addCleanup(conn.close)
        d0 = 1_800_000_000 // 86400 * 86400
        add_version(conn, 1, d0)
        add_version(conn, 2, d0 + 7 * 86400)
        add_version(conn, 3, d0 + 14 * 86400)
        for k in range(30):
            day = PB.day_of(d0 + k * 86400)
            conn.execute("INSERT INTO playbox_forward (version_id, day, total_pct) VALUES (1, ?, ?)", (day, k * 0.1))
            if k >= 7:
                conn.execute("INSERT INTO playbox_forward (version_id, day, total_pct) VALUES (2, ?, ?)",
                             (day, (k - 7) * 0.2))
            if k >= 14:
                conn.execute("INSERT INTO playbox_forward (version_id, day, total_pct) VALUES (3, ?, ?)",
                             (day, -(k - 14) * 0.1))
        conn.commit()
        im = PB.improving(conn)
        self.assertEqual([(p["version"], p["beat"]) for p in im["pairs"]], [(2, True), (3, False)])
        self.assertAlmostEqual(im["pairs"][0]["predecessor_pct"], 2.2)
        self.assertEqual((im["n"], im["beat"], im["share"]), (2, 1, 0.5))
        self.assertEqual(PB.sign_test_p(1, 2), 1.0)
        self.assertAlmostEqual(PB.sign_test_p(9, 10), 22 / 1024)

    def test_daily_returns_and_sharpe(self):
        trades = [{"exit_ts": 86400 * 2 + 5, "pnl": 100.0}, {"exit_ts": 86400 * 3, "pnl": -50.0}]
        self.assertEqual(PB.daily_returns(trades, 1000.0, 86400, 86400 * 3 + 10), [0.0, 0.1, -50 / 1100])
        self.assertIsNone(PB.sharpe([0.0, 0.0, 0.0]))


class TestPanel(unittest.TestCase):
    def test_read_only_panel(self):
        conn = forge_db()
        self.addCleanup(conn.close)
        self.assertIn("no round yet", PB.panel(conn)["missing"])
        PB.ensure_tables(conn)
        PB.fenced(conn)
        with small():
            PB.do_round(conn, now_ts=END + 600, log=lambda m: None, n_singles=8, n_combos=0)
        p = PB.panel(conn)
        self.assertEqual(p["label"], "Playbox: exploration, not evidence")
        self.assertEqual((p["trials_total"], p["live"]), (8, 1))


if __name__ == "__main__":
    unittest.main()
