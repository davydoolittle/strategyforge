"""
Tests for P7.9, the system status strip: system_status.py's pills and banner,
main.heartbeat, and web.status_strip (davesbridge cached, never fetched for
real here).
Run from the repo root:   python -m unittest discover -s tests -v
"""

import os
import sqlite3
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import main  # noqa: E402
import system_status as SS  # noqa: E402

PAIRS = ["BTC-USD", "ETH-USD"]


def ts(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


NOW = ts("2026-12-23 15:00:00")          # a Wednesday, 10:00 in New York: market open
OK = {"ok": True, "status": 200, "body": {"status": "ok", "dry_run": True, "kill_switch": False}}


def db():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE candles (pair TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL,"
              " volume REAL, PRIMARY KEY (pair, ts))")
    return c


def beat(c, age, loop=7):
    main.heartbeat(c, loop, NOW - 86400, "abc123def456", now=NOW - age)


def state(p):
    return p["state"]


class TestCollector(unittest.TestCase):
    def test_stale_heartbeat_is_red_and_raises_the_banner(self):
        c = db()
        beat(c, 20 * 60)
        p = SS.collector(c, NOW, 30)
        self.assertEqual(state(p), "red")
        self.assertIn("stopped or stalled since 2026-12-23 14:40 UTC", p["text"])
        out = SS.panel(c, NOW, loop_sleep_s=30, pairs=PAIRS, bridge_result=OK, bridge_fetched_at=NOW,
                       web_started=NOW - 60, web_hash="x")
        self.assertEqual(out["banner"][0], "Collector looks down — check: docker ps / docker logs strategyforge")
        beat(c, 5)                                              # running again: no collector line
        out = SS.panel(c, NOW, loop_sleep_s=30, pairs=PAIRS, bridge_result=OK, bridge_fetched_at=NOW,
                       web_started=NOW - 60, web_hash="x")
        self.assertFalse(any(b.startswith("Collector") for b in out["banner"]))

    def test_thresholds(self):
        c = db()
        for age, want in ((5, "green"), (59, "green"), (60, "yellow"), (14 * 60, "yellow"), (15 * 60, "red")):
            beat(c, age)
            self.assertEqual(state(SS.collector(c, NOW, 30)), want, age)
        self.assertIn("loop 7", SS.collector(c, NOW - 15 * 60 + 5, 30)["text"])

    def test_no_heartbeat_is_red(self):
        self.assertEqual(state(SS.collector(db(), NOW, 30)), "red")

    def test_heartbeat_is_one_row_rewritten(self):
        c = db()
        beat(c, 100, loop=1)
        beat(c, 10, loop=2)
        self.assertEqual(c.execute("SELECT loop_count, ts, code_hash, loop_sleep_s FROM heartbeat").fetchall(),
                         [(2, NOW - 10, "abc123def456", main.LOOP_SLEEP_S)])


class TestDataPills(unittest.TestCase):
    def test_candles(self):
        c = db()
        self.assertEqual(state(SS.candles(c, NOW, PAIRS)), "red")
        for age, want in ((60 * 60, "green"), (75 * 60, "green"), (76 * 60, "yellow"), (3 * 3600 + 1, "red")):
            c.execute("DELETE FROM candles")
            c.execute("INSERT INTO candles VALUES ('BTC-USD', ?, 1, 1, 1, 1, 1)", (NOW - age,))
            self.assertEqual(state(SS.candles(c, NOW, PAIRS)), want, age)
        c.execute("INSERT INTO candles VALUES ('ETH-USD', ?, 1, 1, 1, 1, 1)", (NOW - 9 * 3600,))
        self.assertIn("behind: ETH-USD", SS.candles(c, NOW, PAIRS)["text"])

    def test_live_signals(self):
        c = db()
        self.assertEqual(state(SS.live_signals(c, NOW)), "red")
        c.execute("CREATE TABLE signals_log (evaluated_at TEXT, post_status TEXT, posted_at TEXT)")
        iso = lambda t: datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
        c.execute("INSERT INTO signals_log VALUES (?, 'posted', ?)", (iso(NOW - 3 * 86400),) * 2)
        c.execute("INSERT INTO signals_log VALUES (?, 'posted', ?)", (iso(NOW - 9 * 86400),) * 2)
        c.execute("INSERT INTO signals_log VALUES (?, 'no_signal', NULL)", (iso(NOW - 50 * 60),))
        p = SS.live_signals(c, NOW)
        self.assertEqual(state(p), "green")
        self.assertEqual([x["text"] for x in p["extra"]], ["1 posted in 7 days"])
        c.execute("INSERT INTO signals_log VALUES (?, 'failed', NULL)", (iso(NOW - 4 * 3600),))
        c.execute("UPDATE signals_log SET evaluated_at=? WHERE post_status='no_signal'", (iso(NOW - 4 * 3600),))
        p = SS.live_signals(c, NOW)
        self.assertEqual(state(p), "red")
        self.assertIn({"text": "1 not delivered in 7 days", "tone": "bad"}, p["extra"])

    def test_equities_only_during_market_hours(self):
        c = db()
        c.execute("INSERT INTO candles VALUES ('AAPL', ?, 1, 1, 1, 1, 1)", (ts("2026-12-22 00:00:00"),))
        self.assertEqual(state(SS.equities(c, NOW, PAIRS)), "green")              # Tue bar on Wed
        self.assertEqual(state(SS.equities(c, ts("2026-12-24 15:00:00"), PAIRS)), "yellow")
        self.assertEqual(state(SS.equities(c, ts("2026-12-28 15:00:00"), PAIRS)), "red")
        closed = SS.equities(c, ts("2026-12-23 22:00:00"), PAIRS)                # 17:00 New York
        self.assertEqual((state(closed), closed["text"]), ("grey", "market closed, last daily bar 2026-12-22"))
        self.assertEqual(state(SS.equities(c, ts("2026-12-26 15:00:00"), PAIRS)), "grey")   # Saturday
        c.execute("INSERT INTO candles VALUES ('BTC-USD', ?, 1, 1, 1, 1, 1)", (NOW,))   # crypto never counts
        self.assertEqual(state(SS.equities(c, ts("2026-12-24 15:00:00"), PAIRS)), "yellow")

    def test_new_york_time_and_daylight_saving(self):
        self.assertEqual(SS.new_york(ts("2026-12-23 14:30:00")).strftime("%H:%M"), "09:30")   # EST
        self.assertEqual(SS.new_york(ts("2026-07-01 13:30:00")).strftime("%H:%M"), "09:30")   # EDT
        self.assertEqual(SS.new_york(ts("2026-03-08 06:59:00")).strftime("%H:%M"), "01:59")   # before the switch
        self.assertEqual(SS.new_york(ts("2026-03-08 07:00:00")).strftime("%H:%M"), "03:00")   # after it
        self.assertEqual(SS.new_york(ts("2026-11-01 05:59:00")).strftime("%H:%M"), "01:59")
        self.assertEqual(SS.new_york(ts("2026-11-01 06:00:00")).strftime("%H:%M"), "01:00")
        self.assertFalse(SS.market_open(ts("2026-12-23 14:29:00")))
        self.assertTrue(SS.market_open(ts("2026-12-23 14:30:00")))
        self.assertFalse(SS.market_open(ts("2026-12-23 21:00:00")))


class TestBridge(unittest.TestCase):
    def test_dry_run_is_amber_never_green(self):
        p = SS.bridge(OK, NOW - 10, NOW)
        self.assertEqual(state(p), "green")
        self.assertIn({"text": "DRY RUN ON", "tone": "amber"}, p["extra"])
        self.assertIn({"text": "kill switch off", "tone": "plain"}, p["extra"])
        off = SS.bridge({**OK, "body": {"dry_run": False, "kill_switch": True}}, NOW, NOW)
        self.assertIn({"text": "DRY RUN OFF: live orders possible", "tone": "bad"}, off["extra"])
        self.assertIn({"text": "kill switch ON", "tone": "amber"}, off["extra"])
        self.assertTrue(all(x["tone"] != "good" for x in p["extra"] + off["extra"]))

    def test_unreachable_or_not_json_is_red(self):
        def refuse(req, t):
            raise OSError("timed out")
        self.assertEqual(state(SS.bridge(SS.fetch_bridge(opener=refuse), NOW, NOW)), "red")

        class Resp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b"<html>tunnel error</html>"

        r = SS.fetch_bridge(opener=lambda req, t: Resp())
        self.assertFalse(r["ok"])
        self.assertIn("not with JSON", SS.bridge(r, NOW, NOW)["text"])

    def test_timeout_and_url(self):
        seen = []

        def opener(req, t):
            seen.append((req.full_url, t))
            raise OSError("x")
        SS.fetch_bridge(opener=opener)
        self.assertEqual(seen, [("https://bridge.davesbridge.xyz/health", 3)])

    def test_cached_sixty_seconds(self):
        calls, cache = [], {}

        def fetch():
            calls.append(1)
            return OK
        SS.cached_bridge(cache, 1000, fetch)
        SS.cached_bridge(cache, 1059, fetch)
        self.assertEqual(len(calls), 1)
        SS.cached_bridge(cache, 1060, fetch)
        self.assertEqual(len(calls), 2)


class TestWeb(unittest.TestCase):
    def test_status_strip_route(self):
        import web
        web.BRIDGE_CACHE.clear()
        c = db()
        beat(c, 5)
        out = web.status_strip(c, now=NOW, fetch=lambda: OK)
        self.assertEqual([p["label"] for p in out["pills"]],
                         ["Collector", "Candles", "Live signals", "davesbridge", "Equities", "Dashboard"])
        self.assertEqual(out["pills"][0]["state"], "green")
        self.assertEqual(out["pills"][-1]["text"].split("code ")[-1], web.WEB_HASH)
        self.assertIn("Candles looks down — check: docker ps / docker logs strategyforge", out["banner"])
        self.assertTrue(any(r.pattern == "^/api/status$" for r, _ in web.ROUTES))
        web.BRIDGE_CACHE.clear()


if __name__ == "__main__":
    unittest.main()
