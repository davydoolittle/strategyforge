"""
Tests for P9.5's trade journal (app/journal.py), its web endpoints, and the
monthly evaluation (app/screens_report.py).
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fast_tmp  # noqa: E402,F401
import journal as JN  # noqa: E402
import screens_report as SR  # noqa: E402
import watchlist as WL  # noqa: E402
import web  # noqa: E402
from test_market_context import TRADE_CALL  # noqa: E402

TOKEN = "j" * 24


def bars(closes, start="2026-01-05"):
    d, out = date.fromisoformat(start), []
    for c in closes:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        out.append((d.isoformat(), c, c, c, c, 1e6))
        d += timedelta(days=1)
    return out


def db(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE instruments (symbol TEXT PRIMARY KEY, asset_class TEXT, session TEXT)")
    conn.execute("INSERT INTO instruments VALUES ('AAPL', 'equity', 'us_equity')")
    conn.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL,"
                 " volume REAL, session TEXT)")
    WL.ensure_watch_table(conn)
    JN.ensure_tables(conn)
    conn.commit()
    return conn


class TestRecord(unittest.TestCase):
    def test_add_validates_and_close(self):
        conn = db()
        tid = JN.add(conn, "aapl", "swing", 200, "2026-11-02", notes="test")
        for bad in (("NOPE", "swing", 200), ("AAPL", "day", 200), ("AAPL", "swing", 0), ("AAPL", "swing", "x")):
            with self.assertRaises(ValueError):
                JN.add(conn, *bad)
        with self.assertRaises(ValueError):
            JN.add(conn, "AAPL", "swing", 200, "2099-01-01")                 # future date
        with self.assertRaises(ValueError):
            JN.close(conn, tid, 210, "2026-10-01")                            # before entry
        JN.close(conn, tid, 210, "2026-11-20")
        with self.assertRaises(ValueError):
            JN.close(conn, tid, 220)                                          # already closed
        self.assertEqual(JN.trades(conn)[0]["status"], "closed")

    def test_measures(self):
        b = bars([100, 110, 105, 99])
        t = {"entry_date": b[0][0], "entry_price": 100.0, "status": "open", "exit_date": None, "exit_price": None}
        m = JN.measures(t, b, [(x[0], 400.0) for x in b])
        self.assertAlmostEqual(m["pnl_pct"], -0.01)
        self.assertAlmostEqual(m["dd_from_peak"], 99 / 110 - 1)
        self.assertEqual(m["days_held"], (date.fromisoformat(b[-1][0]) - date.fromisoformat(b[0][0])).days)
        closed = {**t, "status": "closed", "exit_date": b[2][0], "exit_price": 105.0}
        spy = [(b[0][0], 400.0), (b[2][0], 420.0)]
        self.assertAlmostEqual(JN.measures(closed, b, spy)["spy_pct"], 0.05)


class TestStatus(unittest.TestCase):
    def pos(self, pnl, failed=(), revs=None):
        t = {"window": "position"}
        return JN.status(t, {"pnl_pct": pnl}, {"failed": list(failed)}, [], revs)

    def test_position_rules(self):
        self.assertEqual(self.pos(0.0)[0], "green")
        self.assertEqual(self.pos(0.0, ["P5"])[0], "yellow")
        self.assertEqual(self.pos(-0.16)[0], "yellow")
        st, why = self.pos(-0.26)
        self.assertEqual(st, "red")
        self.assertIn("-26.0%", why[0])                                       # the triggering number
        self.assertEqual(self.pos(0.0, ["P1", "P5"])[0], "red")
        self.assertEqual(self.pos(0.0, revs=[10, 12, 11])[0], "red")          # year-on-year decline

    def test_swing_rules(self):
        t = {"window": "swing", "entry_date": "2026-01-05"}
        up = bars([100 + i for i in range(200)])
        self.assertEqual(JN.status(t, {"pnl_pct": 0.0}, {}, up)[0], "green")
        dip = bars([100 + i for i in range(190)] + [255] * 10)                # under the 50-day, above the 150-day
        self.assertEqual(JN.status(t, {"pnl_pct": 0.0}, {}, dip)[0], "yellow")
        self.assertEqual(JN.status(t, {"pnl_pct": -0.08}, {}, up)[0], "yellow")
        self.assertEqual(JN.status(t, {"pnl_pct": -0.11}, {}, up)[0], "red")
        crash = bars([100 + i for i in range(190)] + [150] * 10)              # under the 150-day
        self.assertEqual(JN.status(t, {"pnl_pct": 0.0}, {}, crash)[0], "red")
        st, why = JN.status(t, {"pnl_pct": 0.0}, {"earnings": {"flag": True, "basis": "2025-12-01"}}, up)
        self.assertEqual(st, "yellow")
        self.assertIn("2025-12-01", why[0])

    def test_two_weekly_closes_below_the_50_day(self):
        t = {"window": "swing", "entry_date": "2026-01-05"}
        b = bars([200 - 0.2 * i for i in range(150)] + [100.0] * 25)          # far below the 50-day for weeks
        st, why = JN.status(t, {"pnl_pct": 0.0}, {}, b)
        self.assertEqual(st, "red")
        self.assertTrue(any("two consecutive weekly closes" in w for w in why))
        for w in why:
            self.assertIsNone(TRADE_CALL.search(w))


class TestDelete(unittest.TestCase):
    def test_hidden_everywhere_but_kept(self):
        conn = db()
        a = JN.add(conn, "AAPL", "position", 200, "2026-11-30")
        b = JN.add(conn, "AAPL", "position", 210, "2026-11-30")
        JN.delete(conn, a)
        self.assertEqual([t["id"] for t in JN.trades(conn)], [b])                 # the panel and reports read this
        self.assertEqual([t["id"] for t in JN.trades(conn, include_closed=False)], [b])   # the daily status too
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trades_journal").fetchone()[0], 2)   # row kept
        with self.assertRaises(ValueError):
            JN.delete(conn, a)                                                    # already hidden
        with self.assertRaises(ValueError):
            JN.close(conn, a, 220)                                                # a hidden trade cannot be closed
        JN.restore(conn, a)
        self.assertEqual([t["id"] for t in JN.trades(conn)], [a, b])

    def test_old_table_without_the_column_still_reads(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE trades_journal (id INTEGER PRIMARY KEY, ticker TEXT, window TEXT, entry_date TEXT,"
                     " entry_price REAL, size REAL, notes TEXT, exit_date TEXT, exit_price REAL, status TEXT,"
                     " created_at TEXT)")
        conn.execute("INSERT INTO trades_journal (ticker, window, entry_date, entry_price, status) VALUES"
                     " ('AAPL', 'swing', '2026-11-30', 1.0, 'open')")
        self.assertEqual(len(JN.trades(conn)), 1)


class TestHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.db = os.path.join(cls.dir, "forge.db")
        conn = db(cls.db)
        conn.execute("INSERT INTO candles VALUES ('AAPL', 1764201600, 1, 1, 1, 233.5, 1, 'us_equity')")
        conn.commit()
        conn.close()
        cls.srv = web.make_server("127.0.0.1", 0, cls.db, TOKEN)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def call(self, method, path, body=None, token=TOKEN):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     method=method, headers={"Content-Type": "application/json",
                                                             **({"Authorization": f"Bearer {token}"} if token else {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")

    def test_mark_and_close(self):
        self.assertEqual(self.call("POST", "/api/journal", {"ticker": "AAPL", "window": "swing"}, token=None)[0], 401)
        st, body = self.call("POST", "/api/journal", {"ticker": "AAPL", "window": "swing", "notes": "x"})
        self.assertEqual(st, 200)
        tid = body["id"]
        conn = sqlite3.connect(self.db)
        self.assertEqual(conn.execute("SELECT entry_price FROM trades_journal WHERE id=?", (tid,)).fetchone()[0], 233.5)
        self.assertEqual(self.call("POST", "/api/journal", {"ticker": "AAPL", "window": "day"})[0], 400)
        self.assertEqual(self.call("POST", f"/api/journal/{tid}/close", {"exit_price": 240})[0], 200)
        self.assertEqual(self.call("POST", f"/api/journal/{tid}/close", {"exit_price": 240})[0], 400)
        st, j = self.call("GET", "/api/journal")
        self.assertEqual(j["trades"][0]["status"], "closed")
        self.assertEqual(self.call("POST", f"/api/journal/{tid}/delete", token=None)[0], 401)
        self.assertEqual(self.call("POST", f"/api/journal/{tid}/delete"), (200, {"deleted": tid}))
        self.assertEqual(self.call("GET", "/api/journal")[1]["trades"], [])
        self.assertEqual(self.call("POST", f"/api/journal/{tid}/delete")[0], 400)   # nothing left to delete
        conn = sqlite3.connect(self.db)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM trades_journal").fetchone()[0], 1)   # kept, hidden

    def test_fence_still_blocks_other_tables(self):
        conn = web.connect_watchlist(self.db)
        self.addCleanup(conn.close)
        for sql in ("INSERT INTO journal_status VALUES (1, 'x', 'red', '[]')", "DELETE FROM trades_journal",
                    "UPDATE instruments SET session='x'", "SELECT * FROM candles"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                conn.execute(sql)


class TestReports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.db = os.path.join(self.dir, "forge.db")
        self.conn = db(self.db)
        import trade_windows as TW
        TW.ensure_basket_tables(self.conn)
        d, k, nav = date(2026, 11, 27), 0, 1.0
        while d < date(2027, 7, 15):
            if d.weekday() < 5:
                nav *= 1.0005
                self.conn.execute("INSERT INTO tw_basket_nav VALUES ('swing', ?, ?, ?, '[]')",
                                  (d.isoformat(), nav, 1 + 0.0003 * k))
                k += 1
            d += timedelta(days=1)
        self.conn.execute("INSERT INTO tw_basket_periods VALUES ('swing', 'A', '2026-12-07', '2026-12-14', 0.02)")
        self.conn.execute("INSERT INTO tw_basket_rebal VALUES ('swing', '2026-12-07', '2026-12-04', ?, 0.5)", (json.dumps(["A"]),))
        self.conn.commit()

    def test_monthly_once_and_findings_at_six_months(self):
        with mock.patch.object(SR, "months_done", return_value=[f"2026-{m:02d}" for m in (11, 12)]):
            out = SR.monthly(self.conn, db_path=self.db, log=lambda *a: None, notify=False)
        self.assertEqual(len(out), 2)
        text = open(out[1]).read()
        self.assertIn("swing basket", text)
        self.assertIn("not a validated strategy", text)
        self.assertIsNone(TRADE_CALL.search(text))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "reports", "findings_auto_swing.md")))   # < 6 months
        months = ["2026-11", "2026-12"] + [f"2027-{m:02d}" for m in range(1, 7)]
        with mock.patch.object(SR, "months_done", return_value=months):
            again = SR.monthly(self.conn, db_path=self.db, log=lambda *a: None, notify=False)
        self.assertNotIn(out[0], again)                                       # written once
        entry = os.path.join(self.dir, "reports", "findings_auto_swing.md")
        self.assertTrue(os.path.exists(entry))
        self.assertIn("first six months", open(entry).read())
        findings = os.path.join(self.dir, "FINDINGS.md")
        with open(findings, "w") as f:
            f.write("intro pinned windows on each candidate (P2.1).\n\n---\n\n## F25. last\n")
        self.assertEqual(SR.append_findings(findings, self.db), ["F26 (swing)"])
        self.assertIn("## F26. Swing trade-window paper basket", open(findings).read())
        self.assertEqual(SR.append_findings(findings, self.db), [])                         # only once


if __name__ == "__main__":
    unittest.main()
