"""
Tests for Phase 17 part C2 (V2_PROMPT 8m part C): the engine's 5-minute
stock source (regular hours, finished bars, QQQ's costs for rows without
costs), the eq_bars_5m top-up (append only, split refusal), and the playbox's
nasdaq5m group.
"""

import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import engine  # noqa: E402
import eq_bars_5m as E  # noqa: E402
import main  # noqa: E402
import playbox as PB  # noqa: E402
import strategies  # noqa: E402

# 2026-12-28 (Mon) 14:30 UTC = 09:30 New York
OPEN = int(datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc).timestamp())


def sessions(n_days, seed=1):
    import random
    rng = random.Random(seed)
    out, px = [], 100.0
    for d in range(n_days):
        day = OPEN + d * 86400
        if datetime.fromtimestamp(day, timezone.utc).weekday() >= 5:
            continue
        for k in range(78):
            o = px
            px = px * (1 + rng.gauss(0, 0.003))
            out.append((day + k * 300, o, max(o, px) * 1.001, min(o, px) * 0.999, px, 1000.0))
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sdb = os.path.join(self.tmp.name, "stocks.db")
        s = sqlite3.connect(self.sdb)
        E.ensure_tables(s)
        self.bars = sessions(40)
        s.executemany("INSERT INTO eq_bars_5m VALUES ('AAPL', ?, ?, ?, ?, ?, ?)", self.bars)
        s.commit()
        s.close()
        self.env = mock.patch.dict(os.environ, {"STOCKS_DB": self.sdb})
        self.env.start()
        PB._stocks = None
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE instruments (symbol TEXT PRIMARY KEY, asset_class TEXT, tick_size REAL,"
                          " session TEXT, spread_bps REAL, slippage_frac REAL, commission_pct REAL, max_leverage REAL)")
        self.conn.execute("INSERT INTO instruments VALUES ('QQQ', 'etf', 0.01, 'us_equity', 2.0, 0.5, 0.0, 2.0)")
        self.conn.execute("INSERT INTO instruments VALUES ('AAPL', 'equity', 0.01, 'us_equity', NULL, 0.5, 0.0, 2.0)")

    def tearDown(self):
        self.env.stop()
        PB._stocks = None
        self.tmp.cleanup()


class TestEngineIntraday(Base):
    def test_backtest_on_5m_bars_with_proxy_costs(self):
        inst = engine.intraday_instrument(self.conn, "AAPL")
        self.assertEqual((inst["spread_bps"], inst["session"], inst["symbol"]), (2.0, "us_equity_5m", "AAPL"))
        cfg = dict(strategies.get("revert").default_cfg(), z_len=10, z_entry=1.5, max_hold_bars=6)
        start = datetime.fromtimestamp(self.bars[400][0], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        end = datetime.fromtimestamp(self.bars[-1][0], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        with mock.patch.object(engine, "check_intraday_bars", lambda pair, ts, now=None: None):
            r = engine.backtest(self.conn, "AAPL", cfg, start, end, 300)
        self.assertGreater(r["n_trades"], 5)
        opens = {b[0]: b[1] for b in self.bars}
        t = r["trades"][0]
        want = opens[t["entry_ts"]] * (1 + 1e-4) if t["dir"] == "long" else opens[t["entry_ts"]] * (1 - 1e-4)
        self.assertAlmostEqual(t["entry"], want)                              # 2 bp spread x 0.5 = 1 bp a fill

    def test_bar_checks(self):
        ts = [b[0] for b in self.bars[:5]]
        engine.check_intraday_bars("AAPL", ts, now=ts[-1] + 300)
        with self.assertRaises(ValueError):
            engine.check_intraday_bars("AAPL", ts, now=ts[-1] + 299)            # the last bar is still forming
        with self.assertRaises(ValueError):
            engine.check_intraday_bars("AAPL", [OPEN - 300], now=OPEN + 10 ** 6)  # 09:25: not regular hours

    def test_no_costs_anywhere_refused(self):
        self.conn.execute("DELETE FROM instruments")
        with self.assertRaises(ValueError):
            engine.intraday_instrument(self.conn, "AAPL")

    def test_daily_path_unchanged(self):
        self.assertEqual(engine.INTRADAY_TF, 300)
        with self.assertRaises(ValueError):
            engine.check_session_bars("SPY", [OPEN], 300)                       # the ETF path still wants 1d


def fake_api(bars_by_symbol, calls=None):
    def get(url, headers):
        from urllib.parse import parse_qs, urlparse
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        if calls is not None:
            calls.append(q)
        lo = datetime.fromisoformat(q["start"].replace("Z", "+00:00")).timestamp()
        hi = datetime.fromisoformat(q["end"].replace("Z", "+00:00")).timestamp()
        sym = q["symbols"]
        bars = [{"t": datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "o": o, "h": h, "l": l,
                 "c": c, "v": v} for t, o, h, l, c, v in bars_by_symbol.get(sym, []) if lo <= t <= hi]
        return {"bars": {sym: bars}, "next_page_token": None}
    return get


class TestTopup(Base):
    def test_appends_only_new_bars_and_never_rewrites(self):
        s = sqlite3.connect(self.sdb)
        stored = self.bars[:300]
        s.execute("DELETE FROM eq_bars_5m")
        s.executemany("INSERT INTO eq_bars_5m VALUES ('AAPL', ?, ?, ?, ?, ?, ?)", stored)
        s.commit()
        changed = [(t, o, h, l, c * (1.0001 if k < 299 else 1.0), v) for k, (t, o, h, l, c, v) in enumerate(self.bars)]
        with mock.patch.object(E, "SYMBOLS", ("AAPL",)):
            refused = E.topup(s, {}, get=fake_api({"AAPL": changed}), sleep=lambda x: None, log=lambda m: None,
                              now=self.bars[-1][0] + 3600)
        self.assertEqual(refused, [])
        rows = s.execute("SELECT ts, close FROM eq_bars_5m ORDER BY ts").fetchall()
        self.assertEqual(len(rows), len(self.bars))
        self.assertEqual(rows[:300], [(b[0], b[4]) for b in stored])              # stored bars untouched
        self.assertAlmostEqual(rows[300][1], changed[300][4])

    def test_split_refused(self):
        s = sqlite3.connect(self.sdb)
        split = [(t, o / 4, h / 4, l / 4, c / 4, v * 4) for t, o, h, l, c, v in self.bars]
        n0 = s.execute("SELECT COUNT(*) FROM eq_bars_5m").fetchone()[0]
        self.bars.append((self.bars[-1][0] + 86400, 1, 1, 1, 1, 1))
        with mock.patch.object(E, "SYMBOLS", ("AAPL",)):
            refused = E.topup(s, {}, get=fake_api({"AAPL": split}), sleep=lambda x: None, log=lambda m: None,
                              now=self.bars[-1][0] + 10 ** 6)
        self.assertEqual(refused, ["AAPL"])
        self.assertEqual(s.execute("SELECT COUNT(*) FROM eq_bars_5m").fetchone()[0], n0)

    def test_lag_and_regular_hours_only(self):
        s = sqlite3.connect(self.sdb)
        s.execute("DELETE FROM eq_bars_5m WHERE ts > ?", (self.bars[77][0],))
        s.commit()
        extra = self.bars[:156] + [(self.bars[155][0] + 600, 1, 1, 1, 1, 1)]   # 16:05 NY, after the close
        now = self.bars[100][0] + 16 * 60                                         # only bars opened 16 min ago or more
        with mock.patch.object(E, "SYMBOLS", ("AAPL",)):
            E.topup(s, {}, get=fake_api({"AAPL": extra}), sleep=lambda x: None, log=lambda m: None, now=now)
        mx = s.execute("SELECT MAX(ts) FROM eq_bars_5m").fetchone()[0]
        self.assertEqual(mx, self.bars[100][0])
        self.assertTrue(all(E.regular(t) for (t,) in s.execute("SELECT ts FROM eq_bars_5m")))


class TestGroup(Base):
    def test_declared(self):
        g = PB.GROUPS["nasdaq5m"]
        self.assertEqual(g["pairs"], ("QQQ", "AAPL", "GOOGL", "MSFT", "NVDA", "AMZN"))
        self.assertEqual((g["tfs"], g["history_days"]), (("5m",), 3 * 365))
        self.assertEqual(PB.tf_s("5m"), 300)
        self.assertEqual(PB.group_of_pair("QQQ", "5m"), "nasdaq5m")
        self.assertEqual(PB.group_of_pair("QQQ", "1d"), "etf")
        self.assertEqual(PB.group_of_pair("QQQ"), "etf")
        self.assertNotIn("5m", PB.g_tfs("crypto"))

    def test_freeze_and_closes_from_stocks(self):
        s = sqlite3.connect(self.sdb)
        for k, sym in enumerate(("GOOGL", "MSFT", "NVDA", "AMZN")):            # AAPL is in the fixture
            s.executemany(f"INSERT INTO eq_bars_5m VALUES ('{sym}', ?, ?, ?, ?, ?, ?)", self.bars[:200 - k])
        s.commit()
        self.assertEqual(PB.last_closed(self.conn, "nasdaq5m"), None)             # QQQ has no bars yet
        s.executemany("INSERT INTO eq_bars_5m VALUES ('QQQ', ?, ?, ?, ?, ?, ?)", self.bars[:150])
        s.commit()
        self.assertEqual(PB.last_closed(self.conn, "nasdaq5m"), self.bars[149][0] + 299)
        self.assertEqual(PB.close_at(self.conn, "AAPL", self.bars[10][0] + 30, "5m"), self.bars[10][4])

    def test_jobs(self):
        spec = {n: (sch, cmd, to) for n, sch, cmd, to in main.JOB_SPECS}
        self.assertEqual(spec["eq_bars_5m"][:2], ("daily@22:30", "eq_bars_5m.py --topup"))
        self.assertEqual(spec["playbox"][2], 3600)


if __name__ == "__main__":
    unittest.main()
