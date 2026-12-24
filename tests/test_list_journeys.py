"""
Tests for Phase 17 part B, list journeys (list_journeys.py, V2_PROMPT 8m): the
write fence, stints from a calendar, the ride (return vs SPY, worst drop, trend
strip), run-ups (the order rules turned green), base rates against near
stretches that never entered, the kept ETF ranking, the as-of cuts added to the
screens, and the import wall.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import list_journeys as LJ  # noqa: E402
import screen as SC  # noqa: E402
import screens  # noqa: E402

D0 = date(2020, 1, 1)


def cal(n):
    """n weekdays from D0."""
    out, d = [], D0
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def ts(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + 4 * 3600


def db(prices=None):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL,"
                 " volume REAL, session TEXT)")
    conn.execute("CREATE TABLE tw_scores (as_of TEXT, window TEXT, ticker TEXT, rank INTEGER)")
    conn.execute("CREATE TABLE watchlist (ticker TEXT, added_by TEXT, added_on TEXT, status TEXT, status_on TEXT)")
    for sym, series in (prices or {}).items():
        conn.executemany("INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, 1e6, 'us_equity')",
                         [(sym, ts(d), c, c, c, c) for d, c in series])
    LJ.ensure_tables(conn)
    return LJ.fenced(conn)


class TestWalls(unittest.TestCase):
    def test_fence(self):
        conn = db()
        conn.execute("INSERT INTO lj_scores (list, day, ticker) VALUES ('swing', 'd', 'X')")
        conn.execute("DELETE FROM lj_stints WHERE list='swing'")          # derived rows are rebuilt
        conn.execute("INSERT INTO lj_etf_recorded (as_of, symbol, rank) VALUES ('d', 'SPY', 1)")
        for sql in ("INSERT INTO tw_scores VALUES ('d', 'swing', 'X', 1)",
                    "UPDATE watchlist SET status='lapsed'",
                    "DELETE FROM lj_etf_recorded",                            # the kept rankings are the record
                    "UPDATE lj_etf_recorded SET rank=2",
                    "DELETE FROM candles",
                    "CREATE TABLE x (y)"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                conn.execute(sql)

    def test_only_web_imports_it(self):
        app = os.path.join(os.path.dirname(__file__), "..", "app")
        for root, _, files in os.walk(app):
            for f in files:
                if f.endswith(".py") and f not in ("web.py", "list_journeys.py"):
                    with open(os.path.join(root, f)) as fh:
                        self.assertIsNone(re.search(r"^\s*(import list_journeys|from list_journeys)", fh.read(), re.M), f)


class TestCalendar(unittest.TestCase):
    def test_stints_from_days(self):
        c = cal(10)
        got = LJ.stints_from_days(c, {c[1], c[2], c[3], c[6], c[9]})
        self.assertEqual(got, [(c[1], c[3], c[4], 3), (c[6], c[6], c[7], 1), (c[9], c[9], None, 1)])

    def test_week_ends(self):
        days = ["2026-12-14", "2026-12-15", "2026-12-18", "2026-12-21", "2026-12-22"]
        self.assertEqual(LJ.week_ends(days), ["2026-12-18"])                # the newest week is not finished
        self.assertEqual(LJ.week_ends(days[:3]), ["2026-12-18"])           # a Friday ends it


class TestRide(unittest.TestCase):
    def test_return_drop_and_strip(self):
        c = cal(260)
        x = [100.0 + i for i in range(250)] + [349, 360, 300, 330, 340, 350, 351, 352, 353, 354]
        spy = [100.0] * 250 + [100, 101, 102, 103, 104, 105, 106, 107, 108, 109]
        conn = db({"X": list(zip(c, x)), "SPY": list(zip(c, spy))})
        px = LJ.Prices(conn)
        r = LJ.ride(px, "X", c[250], c[255], c[255])
        self.assertAlmostEqual(r["ret"], 350 / 349 - 1)
        self.assertAlmostEqual(r["spy_ret"], 0.05)
        self.assertAlmostEqual(r["excess"], (350 / 349) / 1.05 - 1)
        self.assertAlmostEqual(r["max_dd"], 1 - 300 / 360)
        self.assertEqual(r["sessions"], 5)                                   # the exit day is not part of the stay
        self.assertEqual(len(r["strip"]), 5)
        self.assertEqual(r["strip"][0], "B")
        self.assertEqual(r["entry_state"], "Bull")


class TestBuild(unittest.TestCase):
    """One ticker on a 300-day calendar: near 100-104, listed 105-110, near 150-152
    (never entered), listed 280-299 (still on)."""

    def setUp(self):
        self.c = cal(300)
        c = self.c
        x = [100.0 + 0.5 * i for i in range(300)]
        conn = db({"X": list(zip(c, x)), "SPY": list(zip(c, [100.0 + 0.1 * i for i in range(300)]))})
        conn.executemany("INSERT INTO lj_days VALUES ('tw', ?, 1, 'now')", [(d,) for d in c])

        def row(i, listed, near, failed, s4):
            return ("swing", c[i], "X", listed, near, 1 if listed else None, 5 if listed else 4, json.dumps(failed),
                    json.dumps({"S1": 0.1, "S2": 0.1, "S3": 0.1, "S4": s4, "S5": 0.1}))
        rows = [row(i, 0, 1, ["S4"], -0.01) for i in range(100, 105)]
        rows += [row(i, 1, 0, [], 0.02) for i in range(105, 111)]
        rows += [row(111, 0, 0, ["S1", "S4"], -0.05)]
        rows += [row(i, 0, 1, ["S5"], 0.05) for i in range(150, 153)]
        rows += [row(i, 1, 0, [], 0.03) for i in range(280, 300)]
        conn.executemany("INSERT INTO lj_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.commit()
        self.conn = conn

    def test_stints_runup_and_base_rates(self):
        st, ru, fe = LJ.build_reconstructed(self.conn, "swing", LJ.Prices(self.conn))
        c = self.c
        self.assertEqual([(s[3], s[4], s[5]) for s in st], [(c[105], c[111], 6), (c[280], None, 20)])
        self.assertEqual(st[0][7], "S1, S4")                                  # why it left
        r = json.loads(ru[0][3])
        self.assertEqual(r["days_near"], 5)
        self.assertEqual(r["turned_green"]["S4"], c[105])
        self.assertEqual(r["turned_green"]["S1"], "green throughout")
        self.assertEqual(r["last_rules"], ["S4"])
        self.assertAlmostEqual(r["slack_before_entry"]["S4"], -0.01)
        f = {x[1]: x[3:7] for x in fe}
        self.assertEqual(f["near_5"], (2, 1, 1, 0))         # entry 105 had 5 near days; 280 none; stretch 150-152: 2
        self.assertEqual(f["last_rule_S4"], (2, 1, 1, 0))   # stretch 150-152 was failing S5, not S4
        self.assertEqual(f["last_rule_S5"], (2, 0, 1, 1))
        self.assertEqual(f["bull_now"][0::2], (2, 1))

    def test_a_stretch_that_led_to_an_entry_is_not_a_never_entered_stretch(self):
        st, ru, fe = LJ.build_reconstructed(self.conn, "swing", LJ.Prices(self.conn))
        self.assertEqual({x[1]: x[5] for x in fe}["bull_now"], 1)           # only 150-152 counts, not 100-104

    def test_build_replaces_derived_rows(self):
        LJ.build(self.conn, log=lambda m: None)
        LJ.build(self.conn, log=lambda m: None)
        n = self.conn.execute("SELECT COUNT(*) FROM lj_stints WHERE list='swing' AND kind='reconstructed'").fetchone()[0]
        self.assertEqual(n, 2)
        p = LJ.panel(self.conn, "swing", ticker="x")
        self.assertEqual(len(p["stints"]), 2)
        self.assertEqual(p["label"], "List journeys: descriptive, not advice")
        self.assertIn("winners are over-represented", p["bias"])


class TestRecorded(unittest.TestCase):
    def test_watchlist_and_tw_scores_and_kept_etf(self):
        c = cal(260)
        conn = db({"X": [(d, 100.0 + i) for i, d in enumerate(c)], "SPY": [(d, 100.0) for d in c]})
        conn.set_authorizer(None)
        conn.executemany("INSERT INTO tw_scores VALUES (?, 'swing', 'X', ?)", [(c[250], 1), (c[251], 2), (c[252], None)])
        conn.execute("INSERT INTO watchlist VALUES ('X', 'momentum', ?, 'lapsed', ?)", (c[240], c[245]))
        conn.commit()
        LJ.fenced(conn)
        st = LJ.build_recorded(conn, "swing", LJ.Prices(conn))
        self.assertEqual([(s[3], s[4], s[5]) for s in st], [(c[250], c[252], 2)])
        st = LJ.build_recorded(conn, "momentum", LJ.Prices(conn))
        self.assertEqual([(s[3], s[4], s[7]) for s in st], [(c[240], c[245], f"lapsed on {c[245]}")])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "forge.db")
            with open(os.path.join(d, "screen.json"), "w") as f:
                json.dump({"as_of": "2026-12-18", "rows": [{"symbol": "SPY", "rank": 1, "vol_adj_12m": 1.2}]}, f)
            self.assertEqual(LJ.keep_etf_ranking(conn, path), 1)
            self.assertEqual(LJ.keep_etf_ranking(conn, path), 0)            # kept once per as-of date


class TestScreensAsOf(unittest.TestCase):
    def test_closes_cut_and_default_unchanged(self):
        c = cal(300)
        conn = db({"X": [(d, 100.0 + i) for i, d in enumerate(c)]})
        self.assertEqual(SC.closes(conn, "X", 5)[-1][1], 399.0)
        self.assertEqual(SC.closes(conn, "X", 5, LJ.end_ts(c[260]))[-1][1], 360.0)
        self.assertEqual(len(SC.closes(conn, "X", 5, LJ.end_ts(c[260]))), 5)

    def test_momentum_wrapper_and_near_band(self):
        c = cal(300)
        prices = {f"S{k}": [(d, 100.0 * (1 + 0.001 * k) ** i * (1.01 if i % 2 else 0.99)) for i, d in enumerate(c)]
                  for k in range(20)}
        conn = db(prices)
        syms = sorted(prices)
        self.assertEqual(screens.momentum(conn, syms), screens.momentum_ranked(conn, syms)[0])
        rows = LJ.score_momentum(conn, c[-1], syms)
        listed = [r[2] for r in rows if r[3]]
        self.assertEqual(listed, [s for s, _ in screens.momentum(conn, syms)])
        self.assertEqual(len(rows), 4)                                     # top 2k, k = 2 of 20


if __name__ == "__main__":
    unittest.main()
