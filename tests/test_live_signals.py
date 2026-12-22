"""
Tests for P4.6 engine-native forward signals: live_signals.py, its chaining to
the collector's candle commit (main.candle_pass, JobRunner.trigger,
candle_due), and paper.py / health.py accepting engine-sourced signals.
Run from the repo root:   python -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fast_tmp  # noqa: E402,F401
import health  # noqa: E402
import live_signals as L  # noqa: E402
import main  # noqa: E402
import paper as P  # noqa: E402
from test_paper import H, N_BARS, T0, alert, forge_db, signals_db  # noqa: E402

END = T0 + (N_BARS - 1) * H            # newest stored candle: may still be forming
CLOSED = END - H                       # newest closed bar
URL = {"BRIDGE_URL": "http://bridge.test/webhook"}


def forward_db():
    conn = forge_db()
    P.lineage.set_forward_test(conn, 1)
    return conn


class FakeResp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return b'{"ok": true}'


class Bridge:
    """Records every request; fails the first `fail` calls."""

    def __init__(self, fail=0, conn=None):
        self.calls, self.fail, self.conn, self.seen = [], fail, conn, []

    def __call__(self, req):
        self.calls.append(req)
        if self.conn is not None:          # what signals_log held at the moment of the post
            self.seen.append(self.conn.execute("SELECT post_status FROM signals_log ORDER BY id").fetchall())
        if len(self.calls) <= self.fail:
            raise OSError("connection refused")
        return FakeResp()


def run(conn, cfg=URL, bridge=None, **kw):
    pushes = []
    out = L.run(conn, cfg=cfg, opener=bridge or Bridge(), sleep=lambda s: None, push=pushes.append,
                log=lambda m: None, **kw)
    return out, pushes


def logged(conn):
    cur = conn.execute("SELECT * FROM signals_log ORDER BY bar_ts, id")
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur]


# ----------------------------------------------------------- chaining ---

class TestChainedToTheCandleCommit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = os.path.join(self.dir, "forge.db")
        self.conn = sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE IF NOT EXISTS candles (pair TEXT, ts INTEGER, open REAL, high REAL,"
                          " low REAL, close REAL, volume REAL, PRIMARY KEY (pair, ts))")
        self.conn.execute("CREATE TABLE IF NOT EXISTS poll_errors (ts INTEGER, source TEXT, error TEXT)")
        self.conn.commit()

    def test_live_signals_starts_only_after_the_candles_are_committed(self):
        """The trigger looks at the file from a second connection: if the
        top-up had not committed, that connection could not see the bars."""
        top = (int(main.time.time()) // H) * H
        rows = [[top - k * H, 9.0, 11.0, 10.0, 10.5, 100.0] for k in range(1, 4)]
        seen = []

        class Jobs:
            def trigger(_, name, args):
                other = sqlite3.connect(self.path)
                seen.append((name, args, other.execute("SELECT COUNT(*) FROM candles").fetchone()[0],
                             self.conn.in_transaction))
                other.close()

        self.conn.execute("INSERT INTO candles VALUES ('BTC-USD', ?, 1, 1, 1, 1, 1)", (top - 10 * H,))
        self.conn.commit()
        with mock.patch.object(main, "fetch_coinbase_candles", return_value=rows), \
                mock.patch.object(main.time, "sleep"), mock.patch.object(main, "BACKFILL_DAYS", 0):
            ok = main.candle_pass(self.conn, ["BTC-USD"], Jobs())
        self.assertEqual(ok, ["BTC-USD"])
        self.assertEqual(seen, [("live_signals", "--pairs BTC-USD", 4, False)])

    def test_a_failed_top_up_is_not_evaluated(self):
        calls = []

        class Jobs:
            def trigger(_, name, args):
                calls.append(args)

        def update(conn, pair):
            if pair == "ETH-USD":
                raise RuntimeError("database is locked")

        main.candle_pass(self.conn, ["BTC-USD", "ETH-USD", "SOL-USD"], Jobs(), update=update)
        self.assertEqual(calls, ["--pairs BTC-USD,SOL-USD"])
        calls.clear()
        main.candle_pass(self.conn, ["ETH-USD"], Jobs(), update=update)
        self.assertEqual(calls, [])                                  # nothing committed: not started

    def test_trigger_is_the_only_way_it_starts(self):
        app = os.path.join(self.dir, "app")
        os.makedirs(app)
        with open(os.path.join(app, "ok.py"), "w") as f:
            f.write("import sys\nprint(' '.join(sys.argv[1:]))\n")
        r = main.JobRunner(self.conn, [("live_signals", main.AFTER_CANDLES, "ok.py", 60)], app_dir=app,
                           log_dir=os.path.join(self.dir, "jobs"), db_path=self.path)
        self.addCleanup(lambda: [p.wait() for p, _, _ in r.running.values()])
        for now in (1e9, 1e9 + 7200, 1e9 + 86400 * 30):
            r.step(now)
            self.assertEqual(r.running, {})                          # never due on a timer
        self.assertTrue(r.trigger("live_signals", "--pairs BTC-USD", now=1e9))
        self.assertFalse(r.trigger("live_signals", "--pairs BTC-USD", now=1e9))   # still running
        proc = r.running["live_signals"][0]
        proc.wait(timeout=20)
        r.step(1e9 + 1)
        with open(os.path.join(self.dir, "jobs", "live_signals.log")) as f:
            self.assertIn("--pairs BTC-USD", f.read())
        self.conn.execute("UPDATE jobs SET enabled=0 WHERE name='live_signals'")
        self.assertFalse(r.trigger("live_signals", "", now=1e9 + 2))

    def test_the_real_spec(self):
        spec = {n: (iv, cmd) for n, iv, cmd, _ in main.JOB_SPECS}
        self.assertEqual(spec["live_signals"], (main.AFTER_CANDLES, "live_signals.py"))
        self.assertEqual(main.parse_schedule(main.AFTER_CANDLES)[1], main.AFTER_CANDLES)

    def test_candle_due_a_minute_after_each_top_of_the_hour(self):
        h = 1_800_000_000 // H * H
        self.assertTrue(main.candle_due(h + 1500, 0))                 # start-up: at once
        self.assertFalse(main.candle_due(h + 1800, h + 1500))
        self.assertFalse(main.candle_due(h + H + 30, h + 1500))       # bar just closed: settle first
        self.assertTrue(main.candle_due(h + H + 60, h + 1500))
        self.assertFalse(main.candle_due(h + H + 90, h + H + 60))     # once per hour
        self.assertTrue(main.candle_due(h + 5 * H + 61, h + H + 60))  # after a stall: at once


# ------------------------------------------------------------ evaluate ---

class TestLiveSignals(unittest.TestCase):
    def setUp(self):
        self.conn = forward_db()
        self.addCleanup(self.conn.close)
        self.strat = P.strategy_by_name(self.conn, "SF c1-btc-1h")
        self.ent = P.engine_entries(self.conn, self.strat, CLOSED)

    def back_to(self, bar):
        """The store as it stood when `bar` had just closed: one forming candle after it."""
        self.conn.execute("DELETE FROM candles WHERE ts > ?", (bar + H,))
        self.conn.commit()

    def test_never_evaluates_the_forming_bar(self):
        run(self.conn)
        self.assertEqual([r["bar_ts"] for r in logged(self.conn)], [CLOSED])
        self.assertNotIn(END, {r["bar_ts"] for r in logged(self.conn)})
        run(self.conn)                                               # nothing new has closed
        self.assertEqual(len(logged(self.conn)), 1)

    def test_entry_is_posted_as_the_pine_alert_plus_engine_fields(self):
        bar = max(self.ent)
        self.back_to(bar)
        bridge = Bridge(conn=self.conn)
        run(self.conn, bridge=bridge)
        rows = [r for r in logged(self.conn) if r["kind"] != "none"]
        e = self.ent[bar]
        self.assertEqual([(r["bar_ts"], r["kind"], r["side"]) for r in rows if r["kind"] == "entry"],
                         [(bar, "entry", e["side"])])
        body = json.loads(bridge.calls[-1].data)
        self.assertEqual({k: body[k] for k in ("strategy", "side", "symbol", "tf", "source")},
                         {"strategy": "SF c1-btc-1h", "side": e["side"], "symbol": "BTCUSD", "tf": "60",
                          "source": "engine"})
        self.assertAlmostEqual(body["price"], e["close"])
        self.assertEqual(body["bar"], P._iso(bar) + "Z")
        self.assertEqual(body["code_hash"], L.code_hash("smrt_v41"))
        self.assertNotIn("late", body)
        self.assertEqual(rows[-1]["post_status"], "posted")
        # logged before the post: the row existed, marked 'posting', while the request went out
        self.assertIn(("posting",), bridge.seen[-1])

    def test_exits_are_signals_too(self):
        r = P.engine.backtest(self.conn, "BTC-USD", P.W.pin_cfg(self.strat["cfg"], P._iso(T0 + 300 * H), H),
                              P._iso(T0 + 300 * H), P._iso(CLOSED))
        t = r["trades"][-1]
        self.back_to(t["exit_ts"])
        bridge = Bridge()
        run(self.conn, bridge=bridge)
        ex = [r for r in logged(self.conn) if r["kind"] == "exit"]
        self.assertEqual([(x["bar_ts"], x["side"], x["reason"]) for x in ex], [(t["exit_ts"], t["dir"], t["reason"])])
        body = [json.loads(c.data) for c in bridge.calls if json.loads(c.data)["side"] == "exit"][0]
        self.assertEqual((body["position"], body["reason"]), (t["dir"], t["reason"]))

    def test_never_posts_twice_and_catches_up_late(self):
        bars = sorted(self.ent)[-3:]
        self.back_to(bars[0] - H)
        run(self.conn)
        self.conn.execute("DELETE FROM candles")
        conn2 = forward_db()                                          # all candles back
        for row in conn2.execute("SELECT * FROM candles"):
            self.conn.execute("INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, ?)", row)
        conn2.close()
        self.conn.commit()
        self.back_to(bars[-1])
        bridge = Bridge()
        run(self.conn, bridge=bridge)
        posted = [json.loads(c.data) for c in bridge.calls]
        entries = [p for p in posted if p["side"] in ("long", "short")]
        self.assertEqual([p["bar"] for p in entries], [P._iso(b) + "Z" for b in bars])
        self.assertTrue(all(p.get("late") for p in entries[:-1]))
        self.assertNotIn("late", entries[-1])
        n = len(bridge.calls)
        run(self.conn, bridge=bridge)                                 # same bars again: no post
        self.assertEqual(len(bridge.calls), n)
        L.write_log(self.conn, L.log_rows(self.conn, self.strat, {bars[-1]: [
            {"kind": "entry", "side": "long", "price": 1.0, "reason": None}]}, bars[-1], True))
        self.assertEqual(sum(1 for r in logged(self.conn) if r["bar_ts"] == bars[-1] and r["kind"] == "entry"), 1)

    def test_unreachable_bridge_retries_three_times_then_alerts(self):
        self.back_to(max(self.ent))
        bridge = Bridge(fail=99)
        _, pushes = run(self.conn, bridge=bridge)
        n_sig = sum(1 for r in logged(self.conn) if r["kind"] != "none")
        self.assertEqual(len(bridge.calls), 3 * n_sig)
        self.assertTrue(all(r["post_status"] == "failed" and r["attempts"] == 3
                            for r in logged(self.conn) if r["kind"] != "none"))
        self.assertEqual(len(pushes), n_sig)
        self.assertIn("connection refused", pushes[0])
        run(self.conn, bridge=bridge)                                 # a failed row is not re-sent
        self.assertEqual(len(bridge.calls), 3 * n_sig)

    def test_recovers_on_the_second_try(self):
        self.back_to(max(self.ent))
        bridge = Bridge(fail=1)
        _, pushes = run(self.conn, bridge=bridge)
        sent = sorted((x for x in logged(self.conn) if x["kind"] != "none"), key=lambda x: x["id"])
        self.assertEqual([(x["post_status"], x["attempts"]) for x in sent][0], ("posted", 2))
        self.assertTrue(all(x["post_status"] == "posted" for x in sent))
        self.assertEqual(pushes, [])

    def test_a_crash_mid_post_is_never_resent(self):
        self.back_to(max(self.ent))
        run(self.conn, cfg={})                                        # logged, not configured
        self.conn.execute("UPDATE signals_log SET post_status='posting' WHERE kind != 'none'")
        bridge = Bridge()
        run(self.conn, bridge=bridge)
        self.assertEqual(bridge.calls, [])

    def test_not_configured_logs_and_alerts(self):
        self.back_to(max(self.ent))
        bridge = Bridge()
        _, pushes = run(self.conn, cfg={}, bridge=bridge)
        self.assertEqual(bridge.calls, [])
        self.assertTrue(all(r["post_status"] == "not_configured" for r in logged(self.conn) if r["kind"] != "none"))
        self.assertEqual(len(pushes), 1)
        self.assertIn("BRIDGE_URL", pushes[0])

    def test_secret_goes_where_the_bridge_wants_it_and_is_never_stored(self):
        body = {"strategy": "SF x", "side": "long"}
        for where, check in (("json:passphrase", lambda r: json.loads(r.data)["passphrase"] == "s3cret"),
                             ("header:X-Webhook-Secret", lambda r: r.get_header("X-webhook-secret") == "s3cret"),
                             ("query:token", lambda r: r.full_url.endswith("?token=s3cret"))):
            req = L.build_request({**URL, "BRIDGE_SECRET": "s3cret", "BRIDGE_SECRET_IN": where}, body)
            self.assertTrue(check(req), where)
        with self.assertRaises(ValueError):
            L.build_request({**URL, "BRIDGE_SECRET": "s3cret"}, body)
        self.back_to(max(self.ent))
        run(self.conn, cfg={**URL, "BRIDGE_SECRET": "s3cret", "BRIDGE_SECRET_IN": "json:passphrase"})
        self.assertNotIn("s3cret", json.dumps(logged(self.conn)))

    def test_bridge_env_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        path = os.path.join(d, "bridge.env")
        with open(path, "w") as f:
            f.write("# davesbridge\nBRIDGE_URL=http://x:8090/webhook\nBRIDGE_SECRET='abc'\n")
        self.assertEqual(L.read_bridge_env(path), {"BRIDGE_URL": "http://x:8090/webhook", "BRIDGE_SECRET": "abc"})
        self.assertEqual(L.read_bridge_env(os.path.join(d, "nope.env")), {})

    def test_only_forward_tests_and_only_the_given_pairs(self):
        self.assertEqual(run(self.conn, pairs={"ETH-USD"})[0], [])
        P.lineage.set_forward_test(self.conn, 1, on=False)
        self.assertEqual(run(self.conn)[0], [])

    def test_dry_run_writes_nothing(self):
        self.assertEqual([x[:2] for x in run(self.conn, dry=True)[0]], [(1, 1)])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM main.sqlite_master WHERE name='signals_log'").fetchone())

    def test_code_hash_is_gits(self):
        app = os.path.join(os.path.dirname(__file__), "..", "app")
        try:
            want = subprocess.run(["git", "hash-object", os.path.join(app, "engine.py")], capture_output=True,
                                  text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("no git here")
        self.assertEqual(L.git_blob_hash(os.path.join(app, "engine.py")), want)
        self.assertTrue(L.code_hash("core").startswith(f"engine:{want[:12]}+core:"))


# --------------------------------------------------- paper and health ---

def engine_alert(bar, side, price, **extra):
    p = {"strategy": "SF c1-btc-1h", "side": side, "symbol": "BTCUSD", "tf": "60", "price": price,
         "source": "engine", "code_hash": "x", "bar": P._iso(bar) + "Z", **extra}
    return (bar + H + 61, p)


class TestPaperAcceptsEngineSignals(unittest.TestCase):
    def setUp(self):
        self.conn = forward_db()
        self.addCleanup(self.conn.close)
        self.strat = P.strategy_by_name(self.conn, "SF c1-btc-1h")
        self.ent = sorted(P.engine_entries(self.conn, self.strat, CLOSED).values(), key=lambda e: e["ts"])

    def reconcile(self, payloads):
        s = signals_db(payloads)
        self.addCleanup(s.close)
        return P.reconcile(self.conn, s)

    def test_engine_rows_are_recorded_not_judged(self):
        tv, eng = self.ent[-6:-3], self.ent[-3:]
        flip = "short" if tv[1]["side"] == "long" else "long"
        self.reconcile([alert(tv[0]["ts"], tv[0]["side"], tv[0]["close"]), alert(tv[1]["ts"], flip, 1.0),
                        alert(tv[2]["ts"], tv[2]["side"], tv[2]["close"])]
                       + [engine_alert(e["ts"], e["side"], e["close"]) for e in eng]
                       + [engine_alert(eng[-1]["ts"], "exit", 1.0, position="long", reason="stop")]
                       + [alert(eng[-1]["ts"], eng[-1]["side"], eng[-1]["close"])])     # both on one bar
        rows = self.conn.execute("SELECT bar_ts, side, engine_fired, source, note FROM paper_trades"
                                 " ORDER BY signal_id").fetchall()
        self.assertEqual([r[3] for r in rows], ["tradingview"] * 3 + ["engine"] * 4 + ["tradingview"])
        self.assertEqual([r[2] for r in rows if r[3] == "engine"], [None] * 4)
        self.assertEqual([r[0] for r in rows if r[3] == "engine"], [e["ts"] for e in eng] + [eng[-1]["ts"]])
        self.assertIn("engine exit of long (stop)", rows[6][4])
        self.assertEqual(rows[-1][2], 1)                              # the TradingView alert is still judged
        ev = P.evidence(self.conn, 1)
        self.assertEqual((ev["n_reconciled"], ev["agreed"]), (4, 3))  # engine rows never count
        # the paper position: TradingView up to the first engine signal, the engine from then on
        self.assertEqual(sorted(P.own_alerts(self.conn, self.strat)),
                         [tv[0]["ts"], tv[1]["ts"], tv[2]["ts"]] + [e["ts"] for e in eng])
        self.assertEqual(sorted(P.own_alerts(self.conn, self.strat, source="engine")), [e["ts"] for e in eng])
        with self.assertRaises(SystemExit):
            P.recheck(self.conn, signals_db([]), [4])

    def test_a_tradingview_alert_after_the_switch_does_not_trade(self):
        a, b = self.ent[-4], self.ent[-2]
        flip = "short" if b["side"] == "long" else "long"
        self.reconcile([engine_alert(a["ts"], a["side"], a["close"]), alert(b["ts"], flip, b["close"])])
        self.assertEqual(sorted(P.own_alerts(self.conn, self.strat)), [a["ts"]])

    def test_health_keeps_engine_trades_when_only_engine_signals_exist(self):
        """#5833 (F19) has no TradingView alerts: engine signals must not cut
        its forward window down to the first engine signal."""
        before = health.measure(self.conn, self.strat)
        e = self.ent[-2]
        self.reconcile([engine_alert(e["ts"], e["side"], e["close"])])
        after = health.measure(self.conn, self.strat)
        self.assertEqual((after["source"], after["n_forward"]), (before["source"], before["n_forward"]))
        self.assertEqual(after["source"], "engine")
        t = self.ent[-6]                                               # a TradingView alert: paper, as before
        self.reconcile([engine_alert(e["ts"], e["side"], e["close"]), alert(t["ts"], t["side"], t["close"])])
        self.assertEqual(health.measure(self.conn, self.strat)["source"], "paper")

    def test_report_separates_engine_signals(self):
        import io
        from contextlib import redirect_stdout
        e = self.ent[-2]
        s = self.reconcile([engine_alert(e["ts"], e["side"], e["close"])])
        out = io.StringIO()
        with redirect_stdout(out):
            P.print_report(self.conn, s)
        self.assertIn("1 engine signals from live_signals.py", out.getvalue())
        self.assertIn("not counted in the agreement", out.getvalue())


class TestReplayOfTheTwoDecemberBars(unittest.TestCase):
    """On the live candles, the engine would have sent both #3214 longs that
    TradingView sent (signals 6 and 7), on the same bars. Read-only; skipped
    without the live DB."""

    def test_live(self):
        path = os.environ.get("FORGE_DB", "")
        if not path or not os.path.exists(path):
            self.skipTest("no live DB")
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=60)
        self.addCleanup(conn.close)
        try:
            s = P.strategy_by_name(conn, "SF smrt-v41-eth-3214")
        except sqlite3.OperationalError:
            self.skipTest("live DB has no strategies table")
        if s is None:
            self.skipTest("no #3214 here")
        for bar, close in ((1797537600, 1488.79), (1797714000, 1560.76)):
            got = L.evaluate(conn, s, [bar], bar + 2 * H)[bar]
            self.assertIn({"kind": "entry", "side": "long", "price": close, "reason": None}, got)


if __name__ == "__main__":
    unittest.main()
